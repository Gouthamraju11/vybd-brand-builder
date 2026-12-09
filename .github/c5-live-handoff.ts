import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { eq } from "drizzle-orm";
import { db, listenSql, schema, sql } from "@/db";
import { builder } from "@/lib/builder/client";
import { createBrand, getBrand, leaveBrand, listMembers, transferBrandOwnership } from "@/lib/services/brands";
import { ensureBuilderBrand } from "@/lib/services/builder-sync";
import { acceptInvite, getOrCreateInvite } from "@/lib/services/invites";

const fields = {
  oneLiner: "Refillable scalp oil for thinning hair",
  customer: "Women in their 40s noticing thinning",
  problem: "Treatments feel medical and harsh",
  alternative: "Minoxidil foam",
  positioning: "A gentle daily ritual",
  price: "$38 per kit",
  channels: ["Shopify store"],
  goals: "First 100 orders by March",
};

async function main() {
  const [owner, recipient] = (await db.insert(schema.users).values([
    { name: "Outgoing", email: "prior@smoke.example" },
    { name: "Incoming", email: "next@smoke.example" },
  ]).returning()).map(({ id, role }) => ({ userId: id, role }));
  const brand = await createBrand(owner, { name: "Handoff test" });
  const control = await createBrand(owner, { name: "Control brand" });
  const { token } = await getOrCreateInvite(owner, brand.id);
  await acceptInvite(recipient, token);
  const original = await ensureBuilderBrand(brand.id);
  const controlLink = await ensureBuilderBrand(control.id);
  assert.notEqual(original.builderBrandId, controlLink.builderBrandId);

  const api = builder();
  const saved = await api.putBrief(original.actAs, original.builderBrandId, fields, "chat");
  const run = await api.submitRun(original.actAs, original.builderBrandId);
  await assert.rejects(transferBrandOwnership(owner, brand.id, recipient.userId), /unavailable/);
  assert.equal((await getBrand(owner, brand.id)).ownerId, owner.userId);
  const before = await api.getBrief(original.actAs, original.builderBrandId);
  assert.equal(before.version, saved.version);
  assert.equal(before.fields.oneLiner, fields.oneLiner);
  console.log("PASS: linked transfer defaults off while existing Builder brief and research calls work.");

  process.env.BUILDER_OWNERSHIP_TRANSFER = "1";
  await assert.rejects(transferBrandOwnership(recipient, brand.id, owner.userId), { status: 403 });

  const http = globalThis.fetch;
  let dropped = false;
  globalThis.fetch = async (input, options) => {
    const response = await http(input, options);
    if (!dropped && options?.method === "PUT" && String(input).endsWith("/owner")) {
      assert.equal(response.status, 200);
      dropped = true;
      await response.arrayBuffer();
      throw new Error("Simulated connection loss after Builder committed");
    }
    return response;
  };
  try {
    await assert.rejects(transferBrandOwnership(owner, brand.id, recipient.userId), /Retry with the same member/);
  } finally {
    globalThis.fetch = http;
  }
  assert.equal(dropped, true);
  const pending = await getBrand(owner, brand.id);
  assert.equal(pending.ownerId, owner.userId);
  assert.equal(pending.pendingBuilderOwnership?.targetUserId, recipient.userId);
  await assert.rejects(api.getBrief(original.actAs, original.builderBrandId), { status: 404 });
  await assert.rejects(leaveBrand(recipient, brand.id), /pending ownership transfer/);
  await transferBrandOwnership(owner, brand.id, recipient.userId);
  console.log("PASS: Agent resumed a committed Builder handoff after the HTTP response was lost.");

  const updated = await getBrand(recipient, brand.id);
  const next = await ensureBuilderBrand(brand.id);
  assert.equal(updated.ownerId, recipient.userId);
  assert.equal(updated.pendingBuilderOwnership, null);
  assert.equal(updated.builderOwnerTransferId, pending.pendingBuilderOwnership?.id);
  assert.equal(original.builderBrandId, next.builderBrandId);
  assert.notEqual(original.actAs, next.actAs);
  assert.deepEqual(await api.getBrief(next.actAs, next.builderBrandId), before);
  assert.equal((await api.getRun(next.actAs, run.id)).id, run.id);
  await assert.rejects(api.getRun(original.actAs, run.id), { status: 404 });
  const members = await listMembers(brand.id);
  assert.equal(members.find((member) => member.userId === owner.userId)?.role, "member");
  assert.equal(members.find((member) => member.userId === recipient.userId)?.role, "owner");
  await leaveBrand(owner, brand.id);
  await assert.rejects(getBrand(owner, brand.id), { status: 403 });
  assert.equal((await getBrand(owner, control.id)).ownerId, owner.userId);
  assert.deepEqual(await api.getBrief(controlLink.actAs, controlLink.builderBrandId), { version: 0, fields: {} });
  console.log("PASS: same Builder brand, brief version, and research run; both owner records agree; control brand remains accessible.");

  const controlInvite = await getOrCreateInvite(owner, control.id);
  await acceptInvite(recipient, controlInvite.token);
  await db.update(schema.brands).set({ builderOwnerTransferId: randomUUID() }).where(eq(schema.brands.id, control.id));
  await assert.rejects(transferBrandOwnership(owner, control.id, recipient.userId), /rejected the ownership transfer/);
  const rejected = await getBrand(owner, control.id);
  assert.equal(rejected.ownerId, owner.userId);
  assert.equal(rejected.pendingBuilderOwnership, null);
  const linkAfterRejection = await ensureBuilderBrand(control.id);
  assert.equal(await api.putBrief(linkAfterRejection.actAs, linkAfterRejection.builderBrandId, fields, "chat").then((brief) => brief.version), 1);
  await leaveBrand(recipient, control.id);
  console.log("PASS: a real Builder 409 clears the pending handoff and allows brief writes and member departure.");
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
}).finally(() => Promise.all([sql.end(), listenSql.end()]));
