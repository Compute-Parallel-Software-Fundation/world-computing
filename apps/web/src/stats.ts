export interface Machine {
	id: string;
	name: string;
	online: boolean;
	gpu: string | null;
	vram_free_mib: number | null;
	vram_total_mib: number;
	last_seen: string | null;
}

export function stats(nodes: Machine[]) {
	const live = nodes.filter((node) => node.online);
	return {
		connected: live.length,
		gpu: live.filter((node) => node.gpu).length,
		free: live.reduce((sum, node) => sum + (node.vram_free_mib ?? 0), 0),
	};
}
