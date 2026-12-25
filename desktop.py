"""ZeroPort Qt desktop interface. All backend work runs off the GUI thread."""
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
from PySide6.QtCore import QObject, Signal, Slot, QThread, QTimer, QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem,
    QMessageBox, QFileDialog, QStackedWidget, QHeaderView, QGroupBox, QPlainTextEdit,
    QButtonGroup, QDialog, QFormLayout, QDialogButtonBox, QTextBrowser)
import core

GOOD, BAD, WARN = "#34d399", "#f87171", "#fbbf24"
NAMES = {"caddy": "Caddy web server", "cloudflared": "Cloudflare Tunnel"}


def resource(name):
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name


STYLE = """
QWidget { background:#101827; color:#e5edf8; font-size:14px; }
QLabel, QCheckBox { background:transparent; }
QGroupBox { background:#192538; border:1px solid #34445c; border-radius:12px; margin-top:22px; padding:14px; font-weight:bold; }
QGroupBox::title { subcontrol-origin:margin; left:6px; padding:0 5px; }
QPushButton { background:#26364d; border:1px solid #3b506b; border-radius:8px; padding:9px 14px; }
QPushButton:hover { background:#344b68; }
QPushButton:disabled { color:#64748b; background:#182235; border-color:#26364d; }
QPushButton#primary { background:#2563eb; color:white; border:0; }
QPushButton#primary:hover { background:#1d4ed8; }
QPushButton#nav { text-align:left; background:transparent; border:0; }
QPushButton#nav:hover { background:#1e2c42; }
QPushButton#nav:checked { background:#2563eb; color:white; font-weight:bold; }
QLineEdit,QComboBox,QPlainTextEdit,QTableWidget { background:#111d30; border:1px solid #34445c; border-radius:6px; padding:7px; selection-background-color:#2563eb; }
QHeaderView::section { background:#23324a; padding:8px; border:0; }
QLabel#heading { font-size:27px; font-weight:bold; color:#f8fafc; }
QLabel#muted { color:#a6b6ce; }
QLabel#brand { font-size:23px; font-weight:bold; color:#8bb6ff; }
QLabel#error { color:#f87171; }
"""


def dot(color, text):
    return f'<span style="color:{color}">●</span> {text}'


def clean_host(text):
    text = text.strip().lower()
    if "://" in text:
        text = urlparse(text).hostname or ""
    return text.strip("/")


def describe_domain_result(data):
    """Turn core.add_domain's success data into (all_ok, message)."""
    failed = [r for r in data.get("dns_results", []) if not r["ok"]]
    dns_done = bool(data.get("dns_results")) and not failed
    lines = ["Added: " + ", ".join(data["hosts"]), f"Local port: {data['port']}", ""]
    if dns_done:
        lines.append("DNS records were created. They can take a few minutes to work.")
    else:
        lines.append("DNS still needs attention. In Cloudflare DNS, add a CNAME record pointing to:")
        lines.append(data["cname_target"])
        lines += [""] + [f"{r['hostname']}: {r['message'][:200]}" for r in failed]
    return dns_done, "\n".join(lines)


class Worker(QObject):
    done = Signal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit((True, self.fn()))
        except Exception as e:
            self.done.emit((False, str(e)))


def setup_guide_html(target):
    target = target or "shown after you select “Login &amp; Setup Tunnel”"
    link = '<a style="color:#8bb6ff" href="{}">{}</a>'
    return f"""
<p>Buy your domain from any provider. Its <b>DNS must be managed by Cloudflare</b> (the free plan works).
You do not need to transfer the domain.</p>
<h3>1. Add the domain to Cloudflare</h3>
<p>In the Cloudflare dashboard, add your domain. Check that the imported records include your
email (MX) and any other sites. Cloudflare then shows two nameservers.</p>
<h3>2. Change nameservers where you bought the domain</h3>
<p>Turn DNSSEC off first. Then replace the old nameservers with Cloudflare's two.
Wait until Cloudflare shows the domain as <b>Active</b> (this can take up to 24 hours).</p>
<p>{link.format("https://developers.cloudflare.com/dns/nameservers/update-nameservers/", "Cloudflare's guide, with provider links")}<br>
{link.format("https://www.godaddy.com/help/change-nameservers-for-your-domain-names-664", "GoDaddy")} &nbsp;
{link.format("https://www.hostinger.com/tutorials/how-to-change-domain-nameservers/", "Hostinger")}</p>
<h3>3. Publish in ZeroPort</h3>
<p>Select “Login &amp; Setup Tunnel”, choose your domain in the browser, then use “Add domain”.</p>
<h3>4. Extra domains, or “No DNS record”</h3>
<p>The login covers one domain, so for others add the record yourself in Cloudflare → DNS:</p>
<p>Type: <b>CNAME</b><br>Name: <b>@</b> for the main domain, or <b>www</b>, <b>blog</b> and so on<br>
Target: <b>{target}</b><br>Proxy status: <b>Proxied</b></p>
"""


class GuideDialog(QDialog):
    def __init__(self, parent, target):
        super().__init__(parent)
        self.setWindowTitle("DNS setup guide")
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        text = QTextBrowser(openExternalLinks=True)
        text.setHtml(setup_guide_html(target))
        layout.addWidget(text)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        if target:
            copy = buttons.addButton("Copy DNS target", QDialogButtonBox.ButtonRole.ActionRole)
            copy.clicked.connect(lambda: QApplication.clipboard().setText(target))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AddDomainDialog(QDialog):
    """Keeps what was typed, so it can be shown again after an error."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add domain")
        self.setMinimumWidth(440)
        self.form = form = QFormLayout(self)
        self.host = QLineEdit(placeholderText="example.com or blog.example.com")
        form.addRow("Domain", self.host)
        self.mode = QComboBox()
        self.mode.addItems(["Static website folder", "Local app port"])
        form.addRow("Type", self.mode)
        self.folder_row = QWidget()
        row = QHBoxLayout(self.folder_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.folder = QLineEdit(placeholderText="Leave empty to create one in Sites")
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse)
        row.addWidget(self.folder)
        row.addWidget(browse)
        form.addRow("Folder", self.folder_row)
        self.port = QLineEdit(placeholderText="e.g. 3000")
        form.addRow("Port", self.port)
        self.www = QCheckBox("Also add www")
        form.addRow(self.www)
        self.error = QLabel(objectName="error", wordWrap=True)
        form.addRow(self.error)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Publish")
        form.addRow(self.buttons)
        self.buttons.accepted.connect(self.check)
        self.buttons.rejected.connect(self.reject)
        self.mode.currentIndexChanged.connect(self.update_fields)
        self.host.textChanged.connect(self.suggest_www)
        self.update_fields()
        self.show_error("")

    def browse(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select website folder")
        if chosen:
            self.folder.setText(chosen)

    def update_fields(self):
        static = self.mode.currentIndex() == 0
        self.form.setRowVisible(self.folder_row, static)
        self.form.setRowVisible(self.port, not static)

    def suggest_www(self, text):
        apex = core.is_apex_domain(clean_host(text))
        self.www.setEnabled(apex)
        self.www.setChecked(apex)

    def show_error(self, message):
        self.error.setText(message)
        self.form.setRowVisible(self.error, bool(message))

    def check(self):
        if not core.HOSTNAME_RE.match(clean_host(self.host.text())):
            self.show_error("Enter a valid domain, such as example.com.")
        elif self.mode.currentIndex() == 1 and not (
                self.port.text().isdigit() and 0 < int(self.port.text()) <= 65535):
            self.show_error("Enter a port between 1 and 65535.")
        else:
            self.show_error("")
            self.accept()

    def values(self):
        mode = "static" if self.mode.currentIndex() == 0 else "port"
        return (clean_host(self.host.text()), mode, self.folder.text(), self.port.text(),
                self.www.isChecked())


class Window(QMainWindow):
    domain_checked = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZeroPort • Server Manager")
        self.resize(1120, 760)
        self.setMinimumSize(740, 540)
        self.setWindowIcon(QIcon(str(resource("assets/zeroport-64.png"))))
        self.state = {}
        self.busy = False
        self.callback = None
        self.dns_status = {}
        self.checking = set()
        self.domain_checked.connect(self.show_domain_check)
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(18)
        side = QVBoxLayout()
        outer.addLayout(side, 0)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(resource("assets/zeroport-64.png"))).scaled(
            44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        side.addWidget(logo)
        side.addWidget(QLabel("ZeroPort", objectName="brand"))
        side.addSpacing(20)
        self.pages = QStackedWidget()
        self.nav = QButtonGroup(self)
        for i, name in enumerate(["Dashboard", "Domains", "Services", "Logs"]):
            b = QPushButton(name, objectName="nav", checkable=True, checked=i == 0)
            b.setMinimumWidth(145)
            self.nav.addButton(b, i)
            side.addWidget(b)
        self.nav.idClicked.connect(self.pages.setCurrentIndex)
        side.addStretch()
        guide = QPushButton("DNS setup guide")
        guide.clicked.connect(lambda: GuideDialog(self, self.state.get("cname_target")).exec())
        side.addWidget(guide)
        refresh = QPushButton("Refresh status")
        refresh.clicked.connect(self.reload)
        side.addWidget(refresh)
        outer.addWidget(self.pages, 1)
        self.status = QLabel("Ready", objectName="muted")
        self.statusBar().addWidget(self.status)
        self.build_dashboard()
        self.build_domains()
        self.build_services()
        self.build_logs()
        self.log_timer = QTimer(self, interval=3000)
        self.log_timer.timeout.connect(self.load_log)
        self.pages.currentChanged.connect(self.page_changed)
        self.reload()

    # ---- layout ----
    def page(self, title, subtitle):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(12)
        lay.addWidget(QLabel(title, objectName="heading"))
        lay.addWidget(QLabel(subtitle, objectName="muted", wordWrap=True))
        self.pages.addWidget(w)
        return lay

    def button(self, label, fn, primary=False):
        b = QPushButton(label)
        if primary:
            b.setObjectName("primary")
        b.clicked.connect(lambda checked=False: fn())
        return b

    def build_dashboard(self):
        page = self.page("Dashboard", "Local services and tunnel overview")
        cards = QHBoxLayout()
        page.addLayout(cards)
        self.cards = {}
        for key, title in (("cloudflared", "Cloudflare Tunnel"), ("caddy", "Caddy web server"),
                           ("domains", "Domains")):
            group = QGroupBox(title)
            layout = QVBoxLayout(group)
            value = QLabel("Loading…")
            value.setStyleSheet("font-size:20px; font-weight:bold;")
            detail = QLabel("", objectName="muted", wordWrap=True)
            layout.addWidget(value)
            layout.addWidget(detail)
            layout.addStretch()
            cards.addWidget(group, 1)
            self.cards[key] = (value, detail)
        self.setup = self.button("Login && Setup Tunnel", self.setup_tunnel, primary=True)
        self.install = self.button("Install missing tools", self.install_missing, primary=True)
        page.addWidget(self.install)
        page.addWidget(self.setup)
        self.setup.hide()
        self.install.hide()
        page.addStretch()

    def build_domains(self):
        page = self.page("Domains", "Publish a static folder or a local application through your tunnel.")
        self.empty = QLabel("No domains yet. Select “Add domain” to publish your first site.",
                            objectName="muted", wordWrap=True)
        page.addWidget(self.empty)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Hostname", "Local service", "Type", "DNS status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.update_selection)
        self.table.cellDoubleClicked.connect(lambda row, column: self.open_site())
        page.addWidget(self.table)
        row = QHBoxLayout()
        page.addLayout(row)
        row.addWidget(self.button("Add domain", self.add_domain, primary=True))
        self.open_button = self.button("Open site", self.open_site)
        self.remove_button = self.button("Remove selected", self.remove_domain)
        row.addWidget(self.open_button)
        row.addWidget(self.button("Check DNS", self.check_domains))
        row.addWidget(self.button("Copy DNS target", self.copy_dns))
        row.addWidget(self.remove_button)
        self.update_selection()

    def build_services(self):
        page = self.page("Services", "Control the local Caddy and Cloudflare processes.")
        self.service_labels, self.service_buttons = {}, {}
        for name in ("caddy", "cloudflared"):
            group = QGroupBox(NAMES[name])
            layout = QVBoxLayout(group)
            self.service_labels[name] = QLabel("Unknown")
            layout.addWidget(self.service_labels[name])
            row = QHBoxLayout()
            layout.addLayout(row)
            for action in ("start", "stop", "restart"):
                b = self.button(action.title(), lambda n=name, a=action: self.service(n, a))
                row.addWidget(b)
                self.service_buttons[name, action] = b
            page.addWidget(group)
        page.addStretch()

    def build_logs(self):
        page = self.page("Logs", "Recent error logs, refreshed automatically. They may contain sensitive information.")
        self.logselect = QComboBox()
        for name in ("caddy", "cloudflared"):
            self.logselect.addItem(NAMES[name], name)
        self.logselect.currentIndexChanged.connect(self.load_log)
        page.addWidget(self.logselect)
        self.logtext = QPlainTextEdit(readOnly=True)
        page.addWidget(self.logtext)

    # ---- background work ----
    def task(self, fn, callback=None, message="Working…"):
        if self.busy:
            return
        self.busy = True
        self.callback = callback
        self.centralWidget().setEnabled(False)
        self.status.setText(message)
        self.thread = QThread(self)
        self.worker = Worker(fn)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        # A bound method of the window, so Qt delivers the result on the GUI thread.
        self.worker.done.connect(self.finish)
        self.worker.done.connect(self.thread.quit)
        self.worker.done.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    @Slot(object)
    def finish(self, result):
        ok, value = result
        callback, self.callback = self.callback, None
        self.busy = False
        self.centralWidget().setEnabled(True)
        self.status.setText("Ready")
        if not ok:
            QMessageBox.warning(self, "Operation failed", value)
        elif callback:
            callback(value)

    def reload(self):
        self.task(core.get_state, self.show_state, "Checking status…")

    def show_state(self, s):
        self.state = s
        for name in ("caddy", "cloudflared"):
            inst, svc = s["installed"][name], s["services"][name]
            if not inst["installed"]:
                word, color = "Not installed", WARN
            elif svc["running"]:
                word, color = "Running", GOOD
            else:
                word, color = "Stopped", BAD
            version = inst.get("version") or ""
            self.cards[name][0].setText(dot(color, word))
            self.cards[name][1].setText(version)
            self.service_labels[name].setText(dot(color, word) + (f" &nbsp; {version}" if version else ""))
            for action in ("start", "stop", "restart"):
                usable = inst["installed"] and (svc["running"] == (action != "start"))
                self.service_buttons[name, action].setEnabled(usable)
        tunnel = s.get("tunnel_id")
        if not tunnel:
            self.cards["cloudflared"][0].setText(dot(WARN, "Not set up"))
        else:
            self.cards["cloudflared"][1].setText(f"Tunnel {tunnel}")
        count = len(s["domains"])
        self.cards["domains"][0].setText(str(count))
        self.cards["domains"][1].setText("published hostname" + ("" if count == 1 else "s"))
        missing = [n for n, i in s["installed"].items() if not i["installed"]]
        self.install.setVisible(bool(missing))
        self.setup.setVisible(not tunnel)
        self.setup.setEnabled("cloudflared" not in missing)
        self.table.setRowCount(count)
        for i, d in enumerate(s["domains"]):
            kind = "Static folder" if d["mode"] == "static" else "Local app"
            for j, v in enumerate((d["hostname"], d["service"], kind)):
                item = QTableWidgetItem(str(v))
                item.setToolTip(d.get("folder") or str(v))
                self.table.setItem(i, j, item)
            self.table.setItem(i, 3, QTableWidgetItem())
            self.paint_dns(i, d["hostname"])
        self.table.clearSelection()
        self.empty.setVisible(count == 0)
        self.update_selection()
        self.check_domains()

    # ---- DNS status ----
    def check_domains(self):
        """Check every hostname in the background; the window stays usable."""
        hosts = [d["hostname"] for d in self.state.get("domains", []) if d["hostname"] not in self.checking]
        if not hosts:
            return
        self.checking.update(hosts)
        for row in range(self.table.rowCount()):
            self.paint_dns(row, self.table.item(row, 0).text())

        def check(host):
            try:
                level, message = core.check_domain(host)
            except Exception as e:
                level, message = "warn", f"Check failed: {e}"
            try:
                self.domain_checked.emit(host, level, message)
            except RuntimeError:
                pass  # the window has closed

        def run():
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(check, hosts))

        threading.Thread(target=run, daemon=True).start()

    @Slot(str, str, str)
    def show_domain_check(self, host, level, message):
        self.checking.discard(host)
        self.dns_status[host] = (level, message)
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == host:
                self.paint_dns(row, host)

    def paint_dns(self, row, host):
        level, message = self.dns_status.get(host, ("", "Not checked"))
        if host in self.checking:
            level, message = "", "Checking…"
        item = self.table.item(row, 3)
        item.setText(("● " if level else "") + message)
        item.setToolTip(message)
        item.setForeground(QColor({"ok": GOOD, "warn": WARN, "bad": BAD}.get(level, "#a6b6ce")))

    # ---- actions ----
    def result(self, result):
        ok, msg = result
        if not ok:
            QMessageBox.warning(self, "ZeroPort", str(msg))
        self.reload()

    def setup_tunnel(self):
        self.task(core.tunnel_login_and_create, self.result,
                  "Setting up the tunnel. If a browser opens, finish the Cloudflare login there…")

    def install_missing(self):
        missing = [n for n in ("caddy", "cloudflared")
                   if not self.state.get("installed", {}).get(n, {}).get("installed")]
        if not missing:
            return
        if QMessageBox.question(self, "Install tools", "Download and install " + ", ".join(missing)
                                + " from their GitHub releases?") != QMessageBox.StandardButton.Yes:
            return

        def run():
            for n in missing:
                ok, msg = core.install_binary(n)
                if not ok:
                    return False, msg
            return True, "Installation complete"

        self.task(run, self.result, "Downloading and checking tools…")

    def service(self, n, a):
        if a == "stop" and QMessageBox.question(
                self, "Stop service", f"Stop {n}? Published sites may become unavailable."
        ) != QMessageBox.StandardButton.Yes:
            return
        self.task(lambda: core.service_action(n, a), self.result)

    def add_domain(self):
        self.show_add_dialog(AddDomainDialog(self))

    def show_add_dialog(self, dialog):
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        if QMessageBox.question(self, "Publish domain",
                                f"{values[0]} will be reachable from the public internet. Continue?"
                                ) != QMessageBox.StandardButton.Yes:
            return self.show_add_dialog(dialog)

        def done(r):
            ok, data = r
            if not ok:
                dialog.show_error(str(data.get("error", data)))
                return self.show_add_dialog(dialog)
            dns_done, text = describe_domain_result(data)
            box = QMessageBox.information if dns_done else QMessageBox.warning
            box(self, "Domain added", text)
            self.reload()

        self.task(lambda: core.add_domain(*values), done, "Publishing…")

    def selected_host(self):
        rows = self.table.selectionModel().selectedRows()
        return self.table.item(rows[0].row(), 0).text() if rows else None

    def update_selection(self):
        selected = self.selected_host() is not None
        self.open_button.setEnabled(selected)
        self.remove_button.setEnabled(selected)

    def open_site(self):
        host = self.selected_host()
        if host:
            QDesktopServices.openUrl(QUrl(f"https://{host}"))

    def remove_domain(self):
        host = self.selected_host()
        if host and QMessageBox.question(
                self, "Remove domain", f"Remove {host} from local configuration? DNS records may remain."
        ) == QMessageBox.StandardButton.Yes:
            self.task(lambda: core.remove_domain(host), self.result, "Removing…")

    def copy_dns(self):
        target = self.state.get("cname_target")
        if not target:
            QMessageBox.information(self, "DNS target", "Set up a tunnel first.")
            return
        QApplication.clipboard().setText(target)
        self.status.setText(f"Copied {target}")

    # ---- logs ----
    def page_changed(self, index):
        if index == 3:
            self.load_log()
            self.log_timer.start()
        else:
            self.log_timer.stop()

    def load_log(self):
        p = core.LOGS_DIR / (self.logselect.currentData() + ".err.log")
        try:
            with p.open("rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 65536))
                text = f.read().decode("utf-8", errors="replace")
        except FileNotFoundError:
            text = "No log yet."
        except OSError as e:
            text = str(e)
        if text.strip() == self.logtext.toPlainText().strip():
            return
        bar = self.logtext.verticalScrollBar()
        follow, position = bar.value() >= bar.maximum(), bar.value()
        self.logtext.setPlainText(text)
        bar.setValue(bar.maximum() if follow else position)

    def closeEvent(self, event):
        if self.busy:
            QMessageBox.information(self, "Operation in progress", "Wait for the current operation to finish.")
            event.ignore()
        else:
            event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ZeroPort")
    app.setStyleSheet(STYLE)
    win = Window()
    win.show()
    sys.exit(app.exec())
