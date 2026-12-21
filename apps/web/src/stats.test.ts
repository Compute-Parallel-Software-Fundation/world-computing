import assert from "node:assert/strict";
import test from "node:test";
import { livePower, stats } from "./stats.ts";

test("la puissance exclut les machines déconnectées et distingue zéro d'une mesure absente", () => {
	const node = {
		id: "a",
		name: "A",
		online: true,
		last_seen: null,
		gpu: "Test",
		vram_free_mib: 0,
		vram_total_mib: 1024,
		telemetry: {
			cpu: "Test",
			cores: 4,
			cpu_percent: 0,
			available_mib: 100,
			ram_mib: 200,
			latency_ms: 10,
			gpu_percent: 0,
			temperature_c: 41,
			disk_free_mib: 100,
			power_w: 0,
		},
	};
	assert.deepEqual(
		livePower([
			{ ...node, online: false },
			{ ...node, telemetry: null },
		]),
		{ watts: null, count: 0 },
	);
	assert.deepEqual(
		livePower([
			node,
			{ ...node, id: "b", telemetry: { ...node.telemetry, power_w: 21.5 } },
		]),
		{ watts: 21.5, count: 2 },
	);
});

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
