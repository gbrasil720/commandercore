import psutil


class CPUTopology:
    """
    Módulo responsável por analisar o hardware do computador hospedeiro
    e determinar quais núcleos devem ser usados para background (E-Cores simulados/reais)
    e quais devem ser usados para performance (P-Cores).
    """

    def __init__(self):
        # logical=True conta as threads (Hyper-Threading / SMT)
        # logical=False conta os núcleos físicos reais
        self.total_logical_cores = psutil.cpu_count(logical=True)
        self.total_physical_cores = psutil.cpu_count(logical=False)

    def get_background_cores(self):
        """
        Retorna uma lista com os índices dos 'piores' ou últimos núcleos.
        Ideal para jogar processos de background (Navegadores, Downloads, Discord).
        """
        # Heurística: Processadores modernos (como Intel 12ª/13ª/14ª Gen) colocam os
        # E-Cores (Efficiency) no final da topologia.
        # Mesmo em CPUs normais (AMD Ryzen), isolar nos últimos núcleos afasta a carga
        # do Núcleo 0 (Core 0), que é crítico para o Windows e para os Jogos.

        if self.total_logical_cores <= 2:
            return [1]  # Máquina muito antiga/fraca: separa o último núcleo.

        elif self.total_logical_cores <= 4:
            return [3]  # Quad-core: Isola no último.

        elif self.total_logical_cores <= 8:
            return [6, 7]  # Octa-core: Isola nos dois últimos.

        else:
            # Máquinas potentes (12, 16, 24, 32 threads):
            # Reserva os últimos 25% da CPU estritamente para background.
            bg_count = max(2, self.total_logical_cores // 4)
            start_index = self.total_logical_cores - bg_count
            return list(range(start_index, self.total_logical_cores))

    def get_performance_cores(self):
        """
        Retorna a lista dos melhores núcleos (P-Cores ou núcleos iniciais).
        Ideal para designar Jogos, Renderizadores 3D e Compiladores.
        """
        bg_cores = self.get_background_cores()

        # P-Cores são basicamente todos os núcleos que NÃO estão na lista de background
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


# ==========================================
# BLOCO DE TESTE (Rodar para descobrir os seus núcleos!)
# ==========================================
if __name__ == "__main__":
    topo = CPUTopology()
    print(topo.get_topology_report())
