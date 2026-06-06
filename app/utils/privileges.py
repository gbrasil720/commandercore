import ctypes
import os
import sys


def is_admin():
    """
    Verifica se o processo atual possui privilégios de Administrador no Windows.
    Retorna True se for Admin, False caso contrário.
    """
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def elevate_privileges():
    """
    Se o programa não for Administrador, invoca a janela do UAC do Windows
    pedindo permissão. Se o utilizador aceitar, reinicia o programa como Admin
    e fecha a instância atual.
    """
    if not is_admin():
        print("[Segurança] Solicitando elevação de privilégios via UAC...")
        script = os.path.abspath(sys.argv[0])
        params = " ".join([script] + sys.argv[1:])

        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1
        )

        if ret <= 32:
            print(
                "[Segurança] Permissão negada pelo utilizador. O programa será encerrado."
            )

        sys.exit()
