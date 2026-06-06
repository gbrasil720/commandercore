import os
import sys

base_dir = os.path.dirname(os.path.abspath(__file__))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from utils.privileges import elevate_privileges
from utils.logger import sys_logger

def main():
    sys_logger.info("A verificar privilégios de Administrador...")
    elevate_privileges()
    
    sys_logger.info("Privilégios confirmados. A carregar a Interface Gráfica...")
    
    from ui.main_window import CoreCommanderUI
    
    try:
        app = CoreCommanderUI()
        sys_logger.success("CoreCommander iniciado com sucesso!")
        app.mainloop()
    except Exception as e:
        sys_logger.error(f"Erro fatal ao iniciar a aplicação: {e}")

if __name__ == "__main__":
    main()