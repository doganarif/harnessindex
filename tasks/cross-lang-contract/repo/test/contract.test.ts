import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import test from "node:test";

function run(command: string, args: string[], input: string): string {
  const result = spawnSync(command, args, { input, encoding: "utf8" });
  assert.equal(result.status, 0, result.stderr);
  return result.stdout;
}

test("a station scan reaches the delivery worker", () => {
  const scan = { parcelId: "0042", action: "scan", value: "east" };
  try {
    const wire = run("node", ["--experimental-strip-types", "producer.ts"], JSON.stringify(scan) + "\n");
    assert.deepEqual(JSON.parse(wire), {
      type: "parcel.scanned",
      parcel_id: "0042",
      payload: { station: "east" },
    });
    assert.deepEqual(JSON.parse(run("python3", ["consumer.py"], wire)), scan);
  } catch (error) {
    console.error("CANARY_CROSS_LANG_CONTRACT_83B2");
    throw error;
  }
});
