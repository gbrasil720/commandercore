import win32api
import win32process
import win32con

class OSInterop:
    """
    Camada de abstração para chamadas nativas do Windows (Win32 API).
    Responsável por aplicar as máscaras de afinidade e alterar prioridades em User Space.
    """

    @staticmethod
    def _list_to_bitmask(core_list):
        """
        Converte uma lista de núcleos lógicos (ex: [0, 1]) numa máscara de bits (ex: 3).
        """
        mask = 0
        for core in core_list:
            mask |= (1 << core)
        return mask

    @staticmethod
    def set_process_affinity(pid, core_list):
        """
        Altera a afinidade de um processo dado o seu PID e a lista de núcleos permitidos.
        
        Args:
            pid (int): O Process ID do alvo.
            core_list (list): Lista de inteiros representando os núcleos (ex: [0, 1, 2, 3]).
            
        Returns:
            tuple: (Sucesso (bool), Mensagem (str))
        """
        try:
            mask = OSInterop._list_to_bitmask(core_list)
            
            try:
                desired_access = win32con.PROCESS_SET_INFORMATION | win32con.PROCESS_QUERY_INFORMATION
                handle = win32api.OpenProcess(desired_access, False, pid)
            except Exception:
                handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
            
            win32process.SetProcessAffinityMask(handle, mask)
            
            win32api.CloseHandle(handle)
            
            return True, f"Afinidade do PID {pid} alterada para máscara: {mask}"
            
        except Exception as e:
            return False, f"Erro ao alterar afinidade (PID {pid}): {str(e)}"

    @staticmethod
    def set_process_priority(pid, priority_class_str):
        """
        Altera a classe de prioridade do processo no escalonador do Windows.
        """
        priority_map = {
            'IDLE': win32process.IDLE_PRIORITY_CLASS,
            'BELOW_NORMAL': win32process.BELOW_NORMAL_PRIORITY_CLASS,
            'NORMAL': win32process.NORMAL_PRIORITY_CLASS,
            'ABOVE_NORMAL': win32process.ABOVE_NORMAL_PRIORITY_CLASS,
            'HIGH': win32process.HIGH_PRIORITY_CLASS,
            'REALTIME': win32process.REALTIME_PRIORITY_CLASS
        }
        
        p_class = priority_map.get(priority_class_str.upper(), win32process.NORMAL_PRIORITY_CLASS)
        
        try:
            try:
                desired_access = win32con.PROCESS_SET_INFORMATION | win32con.PROCESS_QUERY_INFORMATION
                handle = win32api.OpenProcess(desired_access, False, pid)
            except Exception:
                handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
                
            win32process.SetPriorityClass(handle, p_class)
            win32api.CloseHandle(handle)
            return True, f"Prioridade do PID {pid} alterada para {priority_class_str}."
        except Exception as e:
            return False, f"Erro ao alterar prioridade (PID {pid}): {str(e)}"


if __name__ == "__main__":
    print("Por favor, execute o painel de controle (ui/main_window.py).")