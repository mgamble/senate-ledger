from dataclasses import dataclass

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static, TextArea


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    value: str = ""
    placeholder: str = ""
    required: bool = False
    choices: tuple[tuple[str, str], ...] | None = None


class FormDialog(ModalScreen[dict[str, str] | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, title: str, fields: tuple[FieldSpec, ...]) -> None:
        super().__init__()
        self.dialog_title = title
        self.fields = fields

    def compose(self) -> ComposeResult:
        with Vertical(id="form-dialog", classes="dialog"):
            yield Label(self.dialog_title, classes="dialog-title")
            with VerticalScroll(classes="dialog-fields"):
                for field in self.fields:
                    required = " *" if field.required else ""
                    yield Label(f"{field.label}{required}", classes="field-label")
                    if field.choices is not None:
                        yield Select(
                            field.choices,
                            value=field.value or Select.NULL,
                            prompt=field.placeholder or f"Select {field.label.lower()}",
                            id=f"field-{field.key}",
                        )
                    else:
                        yield Input(
                            value=field.value,
                            placeholder=field.placeholder,
                            id=f"field-{field.key}",
                        )
            yield Label("", id="form-error", classes="error")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("Save", variant="primary", id="save")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        if event.button.id != "save":
            return

        result: dict[str, str] = {}
        missing = []
        for field in self.fields:
            widget = self.query_one(f"#field-{field.key}")
            if isinstance(widget, Input):
                value = widget.value.strip()
            elif isinstance(widget, Select):
                value = "" if widget.value is Select.NULL else str(widget.value)
            else:
                value = ""
            result[field.key] = value
            if field.required and not value:
                missing.append(field.label)
        if missing:
            self.query_one("#form-error", Label).update(
                "Required: " + ", ".join(missing)
            )
            return
        self.dismiss(result)


class AttendanceDialog(ModalScreen[dict[str, str] | None]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="attendance-dialog", classes="dialog"):
            yield Label("Record meeting attendance", classes="dialog-title")
            yield Label("Excel attendance file (optional)", classes="field-label")
            yield Input(placeholder="/path/to/attendance.xlsx", id="attendance-file")
            yield Label(
                "Additional emails (one per line or comma-separated)",
                classes="field-label",
            )
            yield TextArea(id="attendance-emails", classes="email-editor")
            yield Label("Reason or note (recommended for corrections)", classes="field-label")
            yield Input(placeholder="Attendance recorded in TUI", id="attendance-reason")
            yield Label("", id="attendance-error", classes="error")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("Preview", variant="primary", id="preview")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        if event.button.id != "preview":
            return
        path = self.query_one("#attendance-file", Input).value.strip()
        emails = self.query_one("#attendance-emails", TextArea).text.strip()
        if not path and not emails:
            self.query_one("#attendance-error", Label).update(
                "Provide a workbook or at least one email."
            )
            return
        self.dismiss(
            {
                "path": path,
                "emails": emails,
                "reason": self.query_one("#attendance-reason", Input).value.strip(),
            }
        )


class ConfirmDialog(ModalScreen[bool]):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, title: str, message: str, confirm_label: str = "Confirm") -> None:
        super().__init__()
        self.dialog_title = title
        self.message = message
        self.confirm_label = confirm_label

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-dialog", classes="dialog"):
            yield Label(self.dialog_title, classes="dialog-title")
            yield Static(self.message, classes="preview")
            with Horizontal(classes="dialog-buttons"):
                yield Button("Cancel", id="cancel")
                yield Button(self.confirm_label, variant="primary", id="confirm")

    def action_cancel(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")


class DetailDialog(ModalScreen[None]):
    BINDINGS = [("escape", "close", "Close"), ("enter", "close", "Close")]

    def __init__(self, title: str, details: str) -> None:
        super().__init__()
        self.dialog_title = title
        self.details = details

    def compose(self) -> ComposeResult:
        with Vertical(id="detail-dialog", classes="dialog"):
            yield Label(self.dialog_title, classes="dialog-title")
            yield Static(self.details, classes="preview")
            yield Button("Close", id="close", variant="primary")

    def action_close(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close":
            self.dismiss(None)
