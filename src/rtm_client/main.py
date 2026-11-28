"""Application entry point."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from rtm_client.transport.mock_worker import MockWorker
from rtm_client.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.set_transport(MockWorker())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
