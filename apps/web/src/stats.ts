export interface Machine {
	telemetry?: {
		zone?: string | null;
		cpu: string;
		cores: number;
		cpu_percent: number;
		available_mib: number;
		ram_mib: number;
		latency_ms: number;
		gpu_percent: number | null;
		power_w?: number | null;
		temperature_c: number | null;
		disk_free_mib: number;
	} | null;
	id: string;
	name: string;
	online: boolean;
	gpu: string | null;
	vram_free_mib: number | null;
	vram_total_mib: number;
	last_seen: string | null;
}

export function livePower(nodes: Machine[]) {
	const readings = nodes.flatMap((node) =>
		node.online && node.telemetry?.power_w != null
			? [node.telemetry.power_w]
			: [],
	);
	return {
		count: readings.length,
		watts: readings.length ? readings.reduce((a, b) => a + b, 0) : null,
	};
}

export function stats(nodes: Machine[]) {
	const live = nodes.filter((node) => node.online);
	return {
		connected: live.length,
		gpu: live.filter((node) => node.gpu).length,
		free: live.reduce((sum, node) => sum + (node.vram_free_mib ?? 0), 0),
	};
}
