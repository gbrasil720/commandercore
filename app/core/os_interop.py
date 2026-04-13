import win32api
import win32con
import win32process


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
            # Deslocamento de bits (Bitwise Left Shift)
            # Ex: core 2 -> 1 << 2 -> 00000100 (em binário) -> 4 (em decimal)
            mask |= 1 << core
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
            # 1. Converter a lista amigável numa máscara de bits que o Windows entenda
            mask = OSInterop._list_to_bitmask(core_list)

            # 2. Obter o 'handle' (controlo) do processo com permissões máximas
            # O parâmetro False indica que processos filhos não herdam este handle
            handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)

            # 3. Executar a chamada de sistema (Syscall)
            win32process.SetProcessAffinityMask(handle, mask)

            # Fechar o handle para libertar memória do sistema
            win32api.CloseHandle(handle)

            return True, f"Afinidade do PID {pid} alterada para máscara: {mask}"

        except Exception as e:
            return False, f"Erro ao alterar afinidade (PID {pid}): {str(e)}"

    @staticmethod
    def set_process_priority(pid, priority_class_str):
        """
        Altera a classe de prioridade do processo no escalonador do Windows.
        """
        # Mapeamento de strings amigáveis para as constantes obscuras da Win32 API
        priority_map = {
            "IDLE": win32process.IDLE_PRIORITY_CLASS,
            "BELOW_NORMAL": win32process.BELOW_NORMAL_PRIORITY_CLASS,
            "NORMAL": win32process.NORMAL_PRIORITY_CLASS,
            "ABOVE_NORMAL": win32process.ABOVE_NORMAL_PRIORITY_CLASS,
            "HIGH": win32process.HIGH_PRIORITY_CLASS,
            "REALTIME": win32process.REALTIME_PRIORITY_CLASS,
        }

        # Padrão: Se a string for inválida, define como NORMAL
        p_class = priority_map.get(
            priority_class_str.upper(), win32process.NORMAL_PRIORITY_CLASS
        )

        try:
            handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, False, pid)
            win32process.SetPriorityClass(handle, p_class)
            win32api.CloseHandle(handle)
            return True, f"Prioridade do PID {pid} elevada para {priority_class_str}."
        except Exception as e:
            return False, f"Erro ao alterar prioridade (PID {pid}): {str(e)}"


# ==========================================
# BLOCO DE TESTE (CUIDADO AO EXECUTAR!)
# ==========================================
if __name__ == "__main__":
    import os
    import time

    # Vamos abrir um bloco de notas para testar, assim não estragamos nenhum processo do sistema
    print("A abrir o Bloco de Notas (notepad.exe) para teste...")
    os.system("start notepad.exe")
    time.sleep(1)  # Dar tempo para ele abrir

    import psutil

    # Procurar o PID do Notepad que acabámos de abrir
    notepad_pid = None
    for proc in psutil.process_iter(["name", "pid"]):
        if proc.info["name"] and "notepad.exe" in proc.info["name"].lower():
            notepad_pid = proc.info["pid"]
            break

    if notepad_pid:
        print(f"Bloco de Notas encontrado! PID: {notepad_pid}")

        # Teste 1: Confinar o Notepad apenas ao Núcleo 0
        print("\n[Teste 1] A tentar isolar o Notepad no Núcleo 0...")
        sucesso, msg = OSInterop.set_process_affinity(notepad_pid, [0])
        print(msg)

        # Teste 2: Aumentar a prioridade para HIGH
        print("\n[Teste 2] A elevar a prioridade do Notepad para HIGH...")
        sucesso_prio, msg_prio = OSInterop.set_process_priority(notepad_pid, "HIGH")
        print(msg_prio)

        print(
            "\nPodes abrir o Gestor de Tarefas do Windows, ir ao separador 'Detalhes', clicar com o botão direito no notepad.exe, e verificar a Afinidade e a Prioridade!"
        )
    else:
        print("Não foi possível encontrar o processo do Notepad.")
