import assert from "node:assert/strict";
import test from "node:test";
import { stats } from "./stats.ts";

test("exclut la mémoire périmée et distingue les machines sans GPU", () => {
	const node = {
		id: "a",
		name: "A",
		online: true,
		gpu: "Test",
		vram_free_mib: 512,
		vram_total_mib: 1024,
		last_seen: "2026-01-01T00:00:00Z",
	};
	assert.deepEqual(
		stats([
			node,
			{ ...node, id: "b", online: false },
			{ ...node, id: "c", gpu: null, vram_free_mib: 0, vram_total_mib: 0 },
		]),
		{ connected: 2, gpu: 1, free: 512 },
	);
});
