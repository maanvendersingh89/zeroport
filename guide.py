"""Step-by-step DNS setup window, with instructions for the chosen domain provider."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

CLOUDFLARE_DASHBOARD = "https://dash.cloudflare.com/"
CLOUDFLARE_HELP = "https://developers.cloudflare.com/dns/nameservers/update-nameservers/"

# name: (steps to reach the nameserver setting, help page)
PROVIDERS = {
    "GoDaddy": (
        ["Sign in and open your Domain Portfolio.", "Select your domain.",
         "Open DNS, then Nameservers.", "Choose “I'll use my own nameservers”."],
        "https://www.godaddy.com/help/change-my-domain-nameservers-664"),
    "Namecheap": (
        ["Sign in and open Domain List.", "Select Manage next to your domain.",
         "Under Nameservers, choose Custom DNS.", "Save with the green tick."],
        "https://www.namecheap.com/support/knowledgebase/article.aspx/767/10/how-to-change-dns-for-a-domain"),
    "Hostinger": (
        ["Sign in to hPanel.", "Select Manage next to your domain.",
         "Open DNS / Nameservers.", "Select Change Nameservers."],
        "https://www.hostinger.com/support/1696789-how-to-change-nameservers-at-hostinger/"),
    "Squarespace (formerly Google Domains)": (
        ["Sign in at domains.squarespace.com.", "Select your domain.",
         "Find the Nameservers section under DNS.", "Choose custom nameservers."],
        CLOUDFLARE_HELP),
    "BigRock": (
        ["Sign in at myorders.bigrock.in.", "Open Orders and select your domain.",
         "Open Name Servers."],
        "https://www.bigrock.in/help/article/Steps-to-update-DNS-records-in-BigRock"),
    "Another provider": (
        ["Sign in where you bought the domain.", "Open the domain's settings.",
         "Find Nameservers (not “DNS records”)."],
        CLOUDFLARE_HELP),
}


def nameserver_text(provider):
    steps = PROVIDERS[provider][0] + [
        "Replace the old nameservers with the two that Cloudflare gave you, then save."]
    return "\n".join(f"{i}.  {step}" for i, step in enumerate(steps, 1))


class GuideDialog(QDialog):
    def __init__(self, parent, target):
        super().__init__(parent)
        self.target = target
        self.setWindowTitle("DNS setup guide")
        self.resize(660, 700)
        outer = QVBoxLayout(self)
        outer.addWidget(self.label(
            "Keep your domain where you bought it. You only need to let Cloudflare manage its DNS."))
        row = QHBoxLayout()
        row.addWidget(QLabel("Where did you buy your domain?"))
        self.provider = QComboBox()
        self.provider.addItems(PROVIDERS)
        row.addWidget(self.provider, 1)
        outer.addLayout(row)

        body = QWidget()
        cards = QVBoxLayout(body)
        cards.setContentsMargins(0, 0, 8, 0)

        first = self.card(cards, "Step 1 · Add your domain to Cloudflare")
        first.addWidget(self.label(
            "Create a free account and add your domain. Check that your email (MX) records were "
            "copied. Cloudflare then shows two nameservers."))
        first.addWidget(self.link("Open Cloudflare", CLOUDFLARE_DASHBOARD), 0, Qt.AlignLeft)

        self.second_box = QGroupBox()
        second = QVBoxLayout(self.second_box)
        cards.addWidget(self.second_box)
        second.addWidget(self.label("Turn DNSSEC off first, if it is on."))
        self.steps = self.label("")
        second.addWidget(self.steps)
        self.help = self.link("Open help page", "")
        second.addWidget(self.help, 0, Qt.AlignLeft)

        third = self.card(cards, "Step 3 · Publish from ZeroPort")
        third.addWidget(self.label(
            "Wait until Cloudflare shows the domain as Active (up to 24 hours). Then sign in from "
            "the Home page and select “Add website”. ZeroPort creates the DNS record."))

        record = self.card(cards, "Only for extra domains, or “No DNS record”")
        record.addWidget(self.label(
            "Add this in Cloudflare → DNS, not at the company you bought the domain from."))
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        for i, (name, value) in enumerate((
                ("Type", "CNAME"),
                ("Name", "@ for the main domain, or www, blog …"),
                ("Target", target or "Shown after you sign in to Cloudflare"),
                ("Proxy status", "Proxied"))):
            grid.addWidget(QLabel(name, objectName="muted"), i, 0)
            shown = self.label(value)
            shown.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(shown, i, 1)
        record.addLayout(grid)
        self.copy = QPushButton("Copy target")
        self.copy.setEnabled(bool(target))
        self.copy.clicked.connect(self.copy_target)
        record.addWidget(self.copy, 0, Qt.AlignLeft)
        cards.addStretch()

        scroll = QScrollArea(widgetResizable=True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(body)
        outer.addWidget(scroll)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.provider.currentTextChanged.connect(self.show_provider)
        self.show_provider(self.provider.currentText())

    def label(self, text):
        return QLabel(text, wordWrap=True)

    def card(self, parent, title):
        box = QGroupBox(title)
        parent.addWidget(box)
        return QVBoxLayout(box)

    def link(self, text, url):
        button = QPushButton(text)
        button.setProperty("url", url)
        button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(button.property("url"))))
        return button

    def show_provider(self, provider):
        short = provider.split(" (")[0]
        where = "your provider" if provider == "Another provider" else short
        self.second_box.setTitle(f"Step 2 · Change nameservers at {where}")
        self.steps.setText(nameserver_text(provider))
        self.help.setProperty("url", PROVIDERS[provider][1])

    def copy_target(self):
        QApplication.clipboard().setText(self.target)
        self.copy.setText("Copied ✓")
