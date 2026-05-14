import sys
from gui import launch_gui
from cli import run_cli_mode


def main():
    """
    Entry point for COBRA Processor - launches GUI by default
    """
    if len(sys.argv) > 1:
        run_cli_mode()
    else:
        launch_gui()


if __name__ == "__main__":
    main()
