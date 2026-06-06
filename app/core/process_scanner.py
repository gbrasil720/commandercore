import psutil
import time

SCAN_CACHE_TTL = 2.0

class ProcessScanner:
    """
    Classe responsável por varrer o Sistema Operacional e coletar
    informações dos processos em execução em tempo real de forma precisa.
    """
    def __init__(self):
        self.last_scan = []
        self.last_scan_time = 0.0
        self._process_cache = {}
        self.cpu_count = psutil.cpu_count(logical=True)

    def is_stale(self):
        """
        Verifica se os dados coletados na última varredura estão desatualizados
        com base no tempo de vida (Time-To-Live) configurado em SCAN_CACHE_TTL.
        """
        return (time.time() - self.last_scan_time) > SCAN_CACHE_TTL

    def get_active_processes(self):
        """
        Retorna uma lista de dicionários contendo os dados dos processos ativos,
        agrupados por nome do executável de forma precisa e normalizada.
        """
        process_list = []
        current_pids = set()
        grouped_procs = {}

        for proc in psutil.process_iter(['pid', 'name', 'memory_info', 'status']):
            try:
                pinfo = proc.info
                pid = pinfo['pid']
                name = pinfo['name']
                
                if not name or pinfo['status'] in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                    continue

                name_lower = name.lower()
                if pid in (0, 4) or name_lower in ("system idle process", "idle", "system"):
                    continue
                
                current_pids.add(pid)

                if pid in self._process_cache:
                    proc_obj = self._process_cache[pid]
                else:
                    proc_obj = proc
                    self._process_cache[pid] = proc_obj
                    try:
                        proc_obj.cpu_percent(interval=None)
                    except Exception:
                        pass

                normalized_cpu = 0.0
                try:
                    raw_cpu = proc_obj.cpu_percent(interval=None)
                    normalized_cpu = raw_cpu / self.cpu_count if self.cpu_count else raw_cpu
                    normalized_cpu = max(0.0, min(100.0, normalized_cpu))
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    normalized_cpu = 0.0

                ram_mb = 0.0
                mem_info = pinfo['memory_info']
                if mem_info is not None:
                    try:
                        ram_mb = getattr(mem_info, 'private', mem_info.rss) / (1024 * 1024)
                    except Exception:
                        ram_mb = mem_info.rss / (1024 * 1024)

                try:
                    affinity = proc_obj.cpu_affinity()
                except (psutil.AccessDenied, AttributeError, NotImplementedError):
                    affinity = "Acesso Negado"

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

        for data in grouped_procs.values():
            data['cpu_usage'] = round(data['cpu_usage'], 1)
            data['cpu_usage'] = min(100.0, data['cpu_usage'])
            data['ram_usage_mb'] = round(data['ram_usage_mb'], 1)
            process_list.append(data)

        dead_pids = set(self._process_cache.keys()) - current_pids
        for dead_pid in dead_pids:
            del self._process_cache[dead_pid]

        process_list = sorted(process_list, key=lambda k: (k['cpu_usage'], k['ram_usage_mb']), reverse=True)
        
        self.last_scan = process_list
        self.last_scan_time = time.time()
        return process_list

if __name__ == "__main__":
    print("A iniciar varredura de processos de forma ultra precisa...")
    
    scanner = ProcessScanner()
    scanner.get_active_processes()
    time.sleep(1.0)
    
    start_time = time.time()
    processos = scanner.get_active_processes()
    end_time = time.time()
    
    print(f"Varredura concluída em {round(end_time - start_time, 3)} segundos.\n")
    print(f"{'QTD. PROCESSOS':<15} | {'NOME':<25} | {'CPU %':<8} | {'RAM (MB)':<10} | {'AFINIDADE'}")
    print("-" * 85)
    
    for p in processos[:15]:
        qtd_pids = f"{len(p['pids'])} proc(s)"
        print(f"{qtd_pids:<15} | {p['name']:<25} | {p['cpu_usage']:<8} | {p['ram_usage_mb']:<10} | {p['affinity']}")