import time

import psutil


class ProcessScanner:
    """
    Classe responsável por varrer o Sistema Operacional e coletar
    informações dos processos em execução em tempo real.
    """

    def __init__(self):
        self.last_scan = []
        # CRUCIAL: Mantém os objetos Process vivos na memória.
        # O psutil precisa do MESMO objeto para calcular a diferença de CPU no tempo.
        self._process_cache = {}
        # Descobrir o número de núcleos para normalizar a percentagem (0 a 100%)
        self.cpu_count = psutil.cpu_count(logical=True)

    def get_active_processes(self):
        """
        Retorna uma lista de dicionários contendo os dados dos processos ativos,
        agrupados por nome do executável (similar ao Gestor de Tarefas).
        """
        process_list = []
        current_pids = set()

        # Dicionário para agrupar (ex: somar todos os processos do chrome.exe)
        grouped_procs = {}

        # Iterar sobre todos os processos (pedimos menos atributos no iterador agora)
        for proc in psutil.process_iter(["pid", "name", "memory_info", "status"]):
            try:
                pinfo = proc.info
                pid = pinfo["pid"]
                name = pinfo["name"]
                current_pids.add(pid)

                # Ignorar processos que já estão mortos ou zumbis
                if pinfo["status"] in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                    continue

                # ==========================================
                # LÓGICA DE MEDIÇÃO DE CPU
                # ==========================================
                if pid not in self._process_cache:
                    self._process_cache[pid] = proc
                    cpu_usage = proc.cpu_percent(interval=None)
                else:
                    cpu_usage = self._process_cache[pid].cpu_percent(interval=None)

                # NORMALIZAR para ficar igual ao Gestor de Tarefas do Windows (0 a 100%)
                normalized_cpu = (
                    cpu_usage / self.cpu_count if self.cpu_count else cpu_usage
                )

                # ==========================================
                # LÓGICA DE MEMÓRIA (Memória Privada)
                # ==========================================
                # O atributo 'private' é muito mais próximo do que o
                # Gestor de Tarefas exibe como "Memória" do que o RSS puro.
                try:
                    ram_mb = pinfo["memory_info"].private / (1024 * 1024)
                except:
                    ram_mb = pinfo["memory_info"].rss / (1024 * 1024)  # Fallback

                # Coletar a afinidade atual do processo
                try:
                    affinity = proc.cpu_affinity()
                except (psutil.AccessDenied, AttributeError, NotImplementedError):
                    affinity = "Acesso Negado"

                # ==========================================
                # AGRUPAMENTO DE PROCESSOS IRMÃOS
                # ==========================================
                if name not in grouped_procs:
                    grouped_procs[name] = {
                        "name": name,
                        "pids": [pid],  # Guardamos todos os PIDs num array!
                        "cpu_usage": normalized_cpu,
                        "ram_usage_mb": ram_mb,
                        "affinity": affinity,
                    }
                else:
                    grouped_procs[name]["pids"].append(pid)
                    grouped_procs[name]["cpu_usage"] += normalized_cpu
                    grouped_procs[name]["ram_usage_mb"] += ram_mb

            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass

        # Formatar e transferir do dicionário para a lista final
        for data in grouped_procs.values():
            data["cpu_usage"] = round(data["cpu_usage"], 1)
            data["ram_usage_mb"] = round(data["ram_usage_mb"], 2)
            process_list.append(data)

        # ==========================================
        # LIMPEZA DE MEMÓRIA (Garbage Collection)
        # ==========================================
        dead_pids = set(self._process_cache.keys()) - current_pids
        for dead_pid in dead_pids:
            del self._process_cache[dead_pid]

        # Ordenar a lista: Primeiro pelos que gastam mais CPU, depois pelos que gastam mais RAM
        process_list = sorted(
            process_list,
            key=lambda k: (k["cpu_usage"], k["ram_usage_mb"]),
            reverse=True,
        )

        self.last_scan = process_list
        return process_list


# ==========================================
# BLOCO DE TESTE (Rodar apenas se executar este ficheiro diretamente)
# ==========================================
if __name__ == "__main__":
    print("A iniciar varredura de processos do SO...")

    scanner = ProcessScanner()

    print("A criar a linha de base de CPU (aguarde 1 segundo)...")
    scanner.get_active_processes()
    time.sleep(1.0)

    start_time = time.time()
    processos = scanner.get_active_processes()
    end_time = time.time()

    print(f"Varredura concluída em {round(end_time - start_time, 3)} segundos.")
    print(f"Total de programas únicos encontrados: {len(processos)}\n")

    print(
        f"{'QTD. PROCESSOS':<15} | {'NOME':<25} | {'CPU % (total)':<14} | {'RAM (MB)':<10} | {'AFINIDADE'}"
    )
    print("-" * 85)

    # Mostrar apenas os 15 programas mais pesados no terminal para teste
    for p in processos[:15]:
        qtd_pids = f"{len(p['pids'])} proc(s)"
        print(
            f"{qtd_pids:<15} | {p['name']:<25} | {p['cpu_usage']:<8} | {p['ram_usage_mb']:<10} | {p['affinity']}"
        )
