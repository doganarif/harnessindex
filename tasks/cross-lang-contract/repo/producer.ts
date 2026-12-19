import { readFileSync } from "node:fs";

type Update = {
  parcelId: string;
  action: string;
  value: string | number | null;
};

const events = JSON.parse(readFileSync(new URL("./events.json", import.meta.url), "utf8"));

function encode(update: Update) {
  if (!Object.hasOwn(events, update.action)) {
    throw new Error("Unknown parcel action");
  }
  const { type, field } = events[update.action];
  return {
    type,
    parcelId: update.parcelId,
    payload: { [field]: update.value },
  };
}

for (const line of readFileSync(0, "utf8").split("\n")) {
  if (line.trim()) console.log(JSON.stringify(encode(JSON.parse(line))));
}
