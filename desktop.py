"""ZeroPort Qt desktop interface. All backend work runs off the GUI thread."""
import sys
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QThread, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QLabel,QPushButton,QLineEdit,QComboBox,QCheckBox,QTableWidget,QTableWidgetItem,
    QMessageBox,QFileDialog,QStackedWidget,QHeaderView,QGroupBox,QPlainTextEdit)
import core

def resource(name):
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name

STYLE = """
QWidget { background:#101827; color:#e5edf8; font-size:14px; }
QMainWindow { background:#101827; }
QGroupBox { background:#192538; border:1px solid #34445c; border-radius:12px; margin-top:12px; padding:14px; font-weight:bold; }
QGroupBox::title { subcontrol-origin:margin; left:14px; padding:0 5px; }
QPushButton { background:#26364d; border:1px solid #3b506b; border-radius:8px; padding:9px 14px; }
QPushButton:hover { background:#344b68; }
QPushButton:disabled { color:#718096; }
QPushButton#primary { background:#2563eb; color:white; border:0; }
QPushButton#primary:hover { background:#1d4ed8; }
QLineEdit,QComboBox,QPlainTextEdit,QTableWidget { background:#111d30; border:1px solid #34445c; border-radius:6px; padding:7px; selection-background-color:#2563eb; }
QHeaderView::section { background:#23324a; padding:8px; border:0; }
QLabel#heading { font-size:27px; font-weight:bold; color:#f8fafc; }
QLabel#muted { color:#a6b6ce; }
QLabel#brand { font-size:23px; font-weight:bold; color:#8bb6ff; }
"""
class Worker(QObject):
    done=Signal(object)
    def __init__(self, fn):
        super().__init__(); self.fn=fn
    def run(self):
        try: self.done.emit((True,self.fn()))
        except Exception as e: self.done.emit((False,str(e)))

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZeroPort • Server Manager")
        self.resize(1120,760); self.setMinimumSize(740,540)
        self.setWindowIcon(QIcon(str(resource("assets/zeroport-64.png"))))
        self.state={}; self.busy=False; self.thread=None
        root=QWidget(); self.setCentralWidget(root)
        outer=QHBoxLayout(root); outer.setContentsMargins(16,16,16,16); outer.setSpacing(18)
        side=QVBoxLayout(); outer.addLayout(side,0)
        brand=QLabel("ZeroPort"); brand.setObjectName("brand");
        logo=QLabel(); logo.setPixmap(QPixmap(str(resource("assets/zeroport-64.png"))).scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation)); side.addWidget(logo); side.addWidget(brand)
        side.addSpacing(20)
        self.pages=QStackedWidget()
        for i,name in enumerate(["Dashboard","Domains","Services","Logs"]):
            b=QPushButton(name); b.setMinimumWidth(145)
            b.clicked.connect(lambda checked=False,j=i:self.pages.setCurrentIndex(j)); side.addWidget(b)
        side.addStretch()
        self.refresh=QPushButton("Refresh status"); self.refresh.clicked.connect(self.reload); side.addWidget(self.refresh)
        outer.addWidget(self.pages,1)
        self.status=QLabel("Ready"); self.status.setObjectName("muted")
        self.statusBar().addWidget(self.status)
        self.dashboard=self.page("Dashboard","Local services and tunnel overview")
        self.summary=QLabel("Loading status…"); self.summary.setWordWrap(True)
        self.dashboard.addWidget(self.summary)
        self.setup=QPushButton("Login & Setup Tunnel"); self.setup.setObjectName("primary")
        self.setup.clicked.connect(self.setup_tunnel); self.dashboard.addWidget(self.setup)
        self.install=QPushButton("Install missing dependencies")
        self.install.clicked.connect(self.install_missing); self.dashboard.addWidget(self.install)
        self.dashboard.addStretch()
        self.domains=self.page("Domains","Publish a static folder or a local application through your tunnel.")
        self.table=QTableWidget(0,3); self.table.setHorizontalHeaderLabels(["Hostname","Local service","Type"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.domains.addWidget(self.table)
        row=QHBoxLayout(); self.domains.addLayout(row)
        for label,fn in [("Add domain",self.add_domain),("Remove selected",self.remove_domain),("DNS target",self.dns)]:
            b=QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
            if label=="Add domain": b.setObjectName("primary")
        self.services=self.page("Services","Control the local Caddy and Cloudflare processes.")
        for name in ("caddy","cloudflared"):
            group=QGroupBox(name); layout=QVBoxLayout(group)
            status=QLabel("Unknown"); setattr(self,name+"_status",status); layout.addWidget(status)
            row=QHBoxLayout(); layout.addLayout(row)
            for action in ("start","stop","restart"):
                b=QPushButton(action.title()); b.clicked.connect(lambda checked=False,n=name,a=action:self.service(n,a)); row.addWidget(b)
            self.services.addWidget(group)
        self.services.addStretch()
        self.logs=self.page("Logs","Recent error logs (may contain sensitive information).")
        self.logselect=QComboBox(); self.logselect.addItems(["caddy","cloudflared"]); self.logs.addWidget(self.logselect)
        b=QPushButton("Load log"); b.clicked.connect(self.load_log); self.logs.addWidget(b)
        self.logtext=QPlainTextEdit(); self.logtext.setReadOnly(True); self.logs.addWidget(self.logtext)
        self.reload()
    def page(self,title,subtitle):
        w=QWidget(); lay=QVBoxLayout(w); lay.setContentsMargins(10,8,10,8); lay.setSpacing(12)
        h=QLabel(title); h.setObjectName("heading"); lay.addWidget(h)
        sub=QLabel(subtitle); sub.setObjectName("muted"); sub.setWordWrap(True); lay.addWidget(sub)
        self.pages.addWidget(w); return lay
    def task(self,fn,callback=None):
        if self.busy: return
        self.busy=True; self.centralWidget().setEnabled(False); self.status.setText("Working…")
        thread=QThread(self); worker=Worker(fn); worker.moveToThread(thread)
        self.thread=thread; self.worker=worker
        thread.started.connect(worker.run)
        def finish(result):
            ok,value=result
            self.busy=False; self.centralWidget().setEnabled(True); self.status.setText("Ready")
            if not ok: QMessageBox.warning(self,"Operation failed",value)
            elif callback: callback(value)
        worker.done.connect(finish)
        worker.done.connect(thread.quit)
        worker.done.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.start()
    def reload(self):
        self.task(core.get_state,self.show_state)
    def show_state(self,s):
        self.state=s
        lines=["Tunnel: "+(s.get("tunnel_id") or "Not configured"),"Domains: "+str(len(s["domains"]))]
        for n in ("caddy","cloudflared"):
            inst=s["installed"][n]; svc=s["services"][n]
            status=("Running" if svc["running"] else "Stopped")
            line=f"{n}: {inst.get('version') or 'Not installed'} • {status}"
            lines.append(line); getattr(self,n+"_status").setText(line)
        self.summary.setText("\n\n".join(lines))
        self.table.setRowCount(len(s["domains"]))
        for i,d in enumerate(s["domains"]):
            for j,v in enumerate((d["hostname"],d["service"],d["mode"])):
                self.table.setItem(i,j,QTableWidgetItem(str(v)))
    def result(self,result):
        ok,msg=result
        if not ok: QMessageBox.warning(self,"ZeroPort",str(msg))
        else: self.status.setText(str(msg)[:120])
        self.reload()
    def setup_tunnel(self):
        self.task(core.tunnel_login_and_create,self.result)
    def install_missing(self):
        missing=[n for n in ("caddy","cloudflared") if not self.state.get("installed",{}).get(n,{}).get("installed")]
        if not missing: QMessageBox.information(self,"Dependencies","Both tools are installed."); return
        if QMessageBox.question(self,"Install tools","Download and install "+", ".join(missing)+" from upstream releases?") != QMessageBox.StandardButton.Yes: return
        def run():
            for n in missing:
                ok,msg=core.install_binary(n)
                if not ok: return False,msg
            return True,"Installation complete"
        self.task(run,self.result)
    def service(self,n,a):
        if a=="stop" and QMessageBox.question(self,"Stop service",f"Stop {n}? Published sites may become unavailable.") != QMessageBox.StandardButton.Yes: return
        self.task(lambda:core.service_action(n,a),self.result)
    def add_domain(self):
        from PySide6.QtWidgets import QDialog,QFormLayout,QDialogButtonBox
        d=QDialog(self); d.setWindowTitle("Add domain"); form=QFormLayout(d)
        host=QLineEdit(); host.setPlaceholderText("example.com"); form.addRow("Domain",host)
        mode=QComboBox(); mode.addItems(["Static website folder","Local app port"]); form.addRow("Type",mode)
        folder=QLineEdit(); folder.setPlaceholderText("Folder path (optional)"); form.addRow("Folder",folder)
        browse=QPushButton("Browse folder"); form.addRow(browse)
        browse.clicked.connect(lambda:folder.setText(QFileDialog.getExistingDirectory(d,"Select website folder") or folder.text()))
        port=QLineEdit(); port.setPlaceholderText("e.g. 3000"); form.addRow("Port",port)
        www=QCheckBox("Also add www"); www.setChecked(True); form.addRow(www)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        form.addRow(buttons); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject)
        if d.exec()!=QDialog.DialogCode.Accepted: return
        h=host.text(); m="static" if mode.currentIndex()==0 else "port"; f=folder.text(); p=port.text(); w=www.isChecked()
        if QMessageBox.question(self,"Publish domain","This may expose the selected service publicly. Continue?")!=QMessageBox.StandardButton.Yes: return
        def done(r):
            ok,data=r
            QMessageBox.information(self,"Domain result",str(data)) if ok else QMessageBox.warning(self,"Domain result",str(data))
            self.reload()
        self.task(lambda:core.add_domain(h,m,f,p,w),done)
    def remove_domain(self):
        row=self.table.currentRow()
        if row<0: return
        host=self.table.item(row,0).text()
        if QMessageBox.question(self,"Remove domain",f"Remove {host} from local configuration? DNS records may remain.")==QMessageBox.StandardButton.Yes:
            self.task(lambda:core.remove_domain(host),self.result)
    def dns(self):
        target=self.state.get("cname_target") or "Set up a tunnel first."
        QMessageBox.information(self,"CNAME target",target)
    def load_log(self):
        p=core.LOGS_DIR/(self.logselect.currentText()+".err.log")
        try:
            with p.open("rb") as f:
                f.seek(0,2); f.seek(max(0,f.tell()-65536)); data=f.read()
            self.logtext.setPlainText(data.decode("utf-8",errors="replace"))
        except FileNotFoundError: self.logtext.setPlainText("No log yet.")
        except OSError as e: self.logtext.setPlainText(str(e))
    def closeEvent(self,event):
        if self.busy:
            QMessageBox.information(self,"Operation in progress","Wait for the current operation to finish.")
            event.ignore()
        else: event.accept()

def main():
    app=QApplication(sys.argv); app.setApplicationName("ZeroPort"); app.setStyleSheet(STYLE)
    win=Window(); win.show(); sys.exit(app.exec())
