import psutil
import time

# Constante de compatibilidade exigida pela UI (Time-To-Live do Cache em segundos)
SCAN_CACHE_TTL = 2.0

class ProcessScanner:
    """
    Classe responsável por varrer o Sistema Operacional e coletar
    informações dos processos em execução em tempo real de forma precisa.
    """
    def __init__(self):
        self.last_scan = []
        self.last_scan_time = 0.0  # Controla o timestamp exato da última varredura bem-sucedida
        # Cache de objetos Process para manter o cálculo de CPU interno de alta fidelidade do psutil
        self._process_cache = {}
        # Descobrir o número de núcleos para normalizar a percentagem global (0 a 100%)
        self.cpu_count = psutil.cpu_count(logical=True)

    def is_stale(self):
        """
        Verifica se os dados coletados na última varredura estão desatualizados
        com base no tempo de vida (Time-To-Live) configurado em SCAN_CACHE_TTL.
        """
        return (time.time() - self.last_scan_time) > SCAN_CACHE_TTL

    def invalidate_cache(self):
        """
        Força a expiração imediata do cache de dados. 
        Assim, a UI sabe que tem de atualizar a tabela imediatamente no próximo ciclo.
        """
        self.last_scan_time = 0.0

    def invalidate_affinity(self, process_names=None):
        """
        Sinaliza para o scanner que a afinidade de certos processos foi alterada.
        Como o nosso scanner atual lê as afinidades em tempo real diretamente do Kernel,
        basta invalidar o cache de tempo para forçar uma atualização visual imediata.
        """
        self.invalidate_cache()

    def get_active_processes(self):
        """
        Retorna uma lista de dicionários contendo os dados dos processos ativos,
        agrupados por nome do executável de forma precisa e normalizada.
        """
        process_list = []
        current_pids = set()
        grouped_procs = {}

        # Iterar sobre todos os processos coletando atributos básicos rapidamente
        for proc in psutil.process_iter(['pid', 'name', 'memory_info', 'status']):
            try:
                pinfo = proc.info
                pid = pinfo['pid']
                name = pinfo['name']
                
                # Ignorar processos sem nome ou já encerrados/zumbis
                if not name or pinfo['status'] in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                    continue

                # ==========================================
                # FILTRO DE PROCESSOS VIRTUAIS DO SISTEMA
                # ==========================================
                # O PID 0 ("System Idle Process" ou "Idle") representa o tempo ocioso da CPU.
                # Processos como o próprio "System" (PID 4) e outros serviços protegidos do Kernel
                # não podem ser otimizados pelo usuário e poluem os dados reais de consumo.
                name_lower = name.lower()
                if pid in (0, 4) or name_lower in ("system idle process", "idle", "system"):
                    continue
                
                current_pids.add(pid)

                # ==========================================
                # LÓGICA DE MEDIÇÃO DE CPU (ROBUSTA VIA OBJETO EM CACHE)
                # ==========================================
                # Reutilizar o mesmo objeto psutil.Process garante que a medição de CPU
                # acumule corretamente os tempos do Kernel sem flutuações e sem travamentos em 0%.
                if pid in self._process_cache:
                    proc_obj = self._process_cache[pid]
                else:
                    proc_obj = proc
                    self._process_cache[pid] = proc_obj
                    # Primeira chamada serve para inicializar os contadores internos do psutil
                    try:
                        proc_obj.cpu_percent(interval=None)
                    except Exception:
                        pass

                normalized_cpu = 0.0
                try:
                    # cpu_percent(interval=None) retorna o uso acumulado de CPU desde a última consulta
                    raw_cpu = proc_obj.cpu_percent(interval=None)
                    # Normaliza pela quantidade de núcleos (psutil retorna até 100% * Cores)
                    normalized_cpu = raw_cpu / self.cpu_count if self.cpu_count else raw_cpu
                    normalized_cpu = max(0.0, min(100.0, normalized_cpu))
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    normalized_cpu = 0.0

                # ==========================================
                # LÓGICA DE MEMÓRIA (MUITO MAIS PRECISA)
                # ==========================================
                ram_mb = 0.0
                mem_info = pinfo['memory_info']
                if mem_info is not None:
                    try:
                        # 'private' representa o Private Working Set no Windows (igual ao Gerenciador de Tarefas)
                        ram_mb = getattr(mem_info, 'private', mem_info.rss) / (1024 * 1024)
                    except Exception:
                        ram_mb = mem_info.rss / (1024 * 1024) # Fallback seguro

                # ==========================================
                # AFINIDADE DE CPU
                # ==========================================
                try:
                    affinity = proc_obj.cpu_affinity()
                except (psutil.AccessDenied, AttributeError, NotImplementedError):
                    affinity = "Acesso Negado"

                # ==========================================
                # AGRUPAMENTO DE PROCESSOS IRMÃOS (Ex: chrome.exe)
                # ==========================================
                if name not in grouped_procs:
                    grouped_procs[name] = {
                        'name': name,
                        'pids': [pid],
                        'cpu_usage': normalized_cpu,
                        'ram_usage_mb': ram_mb,
                        'affinity': affinity
                    }
                else:
                    grouped_procs[name]['pids'].append(pid)
                    grouped_procs[name]['cpu_usage'] += normalized_cpu
                    grouped_procs[name]['ram_usage_mb'] += ram_mb

            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        # Formatar e sanitizar dados consolidados
        for data in grouped_procs.values():
            data['cpu_usage'] = round(data['cpu_usage'], 1)
            # Garante que a soma do uso de CPU de processos irmãos não ultrapasse 100% físicos
            data['cpu_usage'] = min(100.0, data['cpu_usage'])
            data['ram_usage_mb'] = round(data['ram_usage_mb'], 1)
            process_list.append(data)

        # Limpar o cache interno de processos que já morreram para evitar vazamentos de memória
        dead_pids = set(self._process_cache.keys()) - current_pids
        for dead_pid in dead_pids:
            del self._process_cache[dead_pid]

        # Ordenar a lista: Primeiro pelos que gastam mais CPU, depois por RAM
        process_list = sorted(process_list, key=lambda k: (k['cpu_usage'], k['ram_usage_mb']), reverse=True)
        
        self.last_scan = process_list
        self.last_scan_time = time.time()  # Registra o momento exato em que a coleta de dados terminou
        return process_list

# ==========================================
# BLOCO DE TESTE (Rodar apenas se executar este ficheiro diretamente)
# ==========================================
if __name__ == "__main__":
    print("A iniciar varredura de processos de forma ultra precisa...")
    
    scanner = ProcessScanner()
    scanner.get_active_processes()
    time.sleep(1.0) # Espera 1 segundo para gerar delta de CPU inicial estável
    
    start_time = time.time()
    processos = scanner.get_active_processes()
    end_time = time.time()
    
    print(f"Varredura concluída em {round(end_time - start_time, 3)} segundos.\n")
    print(f"{'QTD. PROCESSOS':<15} | {'NOME':<25} | {'CPU %':<8} | {'RAM (MB)':<10} | {'AFINIDADE'}")
    print("-" * 85)
    
    for p in processos[:15]:
        qtd_pids = f"{len(p['pids'])} proc(s)"
        print(f"{qtd_pids:<15} | {p['name']:<25} | {p['cpu_usage']:<8} | {p['ram_usage_mb']:<10} | {p['affinity']}")