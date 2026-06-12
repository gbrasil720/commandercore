import psutil


class CPUTopology:
    """
    Módulo responsável por analisar o hardware do computador hospedeiro
    e determinar quais núcleos devem ser usados para background (E-Cores simulados/reais)
    e quais devem ser usados para performance (P-Cores).
    """

    def __init__(self):
        self.total_logical_cores = psutil.cpu_count(logical=True)
        self.total_physical_cores = psutil.cpu_count(logical=False)

    def get_background_cores(self):
        """
        Retorna uma lista com os índices dos 'piores' ou últimos núcleos.
        Ideal para jogar processos de background (Navegadores, Downloads, Discord).
        """

        if self.total_logical_cores <= 2:
            return [1]

        elif self.total_logical_cores <= 4:
            return [3]

        elif self.total_logical_cores <= 8:
            return [6, 7]

        else:
            bg_count = max(2, self.total_logical_cores // 4)
            start_index = self.total_logical_cores - bg_count
            return list(range(start_index, self.total_logical_cores))

    def get_performance_cores(self):
        """
        Retorna a lista dos melhores núcleos (P-Cores ou núcleos iniciais).
        Ideal para designar Jogos, Renderizadores 3D e Compiladores.
        """
        bg_cores = self.get_background_cores()

        perf_cores = [
            core for core in range(self.total_logical_cores) if core not in bg_cores
        ]
        return perf_cores

    def get_topology_report(self):
        """Gera um relatório de diagnóstico da CPU."""
        bg = self.get_background_cores()
        perf = self.get_performance_cores()

        return (
            f"=== Diagnóstico de Hardware (CPUTopology) ===\n"
            f"Total de Núcleos Físicos: {self.total_physical_cores}\n"
            f"Total de Threads (Lógicos): {self.total_logical_cores}\n"
            f"---------------------------------------------\n"
            f"[🚀 P-CORES] Núcleos VIP: {perf}\n"
            f"[🛡️ E-CORES] Núcleos Lixo/Background: {bg}\n"
            f"============================================="
        )


if __name__ == "__main__":
    topo = CPUTopology()
    print(topo.get_topology_report())
