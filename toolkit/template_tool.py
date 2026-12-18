"""
template_tool.py - copy this file to start a new tool.

1. Copy it into your tool's folder (e.g. my_tool/panel.py) and rename the class.
2. Change `title` and fill in build().
3. In your main program:  from my_tool.panel import MyToolPanel  and add it to
   the list of tools you give ToolApp.

You can also try it on its own:  py -m toolkit.template_tool
"""

from toolkit.app import ToolPanel
from toolkit.blocks import (button_row, heading, labeled_entry, set_text,
                            status_bar, text_area)


class TemplatePanel(ToolPanel):
    title = "Template tool"

    def build(self):
        # 1. The status bar goes first because it sticks to the bottom.
        self.status = status_bar(self, "Type a name and press Greet.")

        # 2. Blocks stack top to bottom in the order you create them.
        heading(self, "A tiny example")
        self.name = labeled_entry(self, "Your name:")
        button_row(self, [("Greet", self.greet), ("Clear", self.clear)])
        self.output = text_area(self, height=6, readonly=True)

        # 3. Optional keyboard shortcut, only active while this tool is shown.
        self.bind_key("<Control-g>", self.greet)

    def greet(self):
        name = self.name.get().strip() or "friend"
        set_text(self.output, f"Hello, {name}!")
        self.status.set("Greeted.")

    def clear(self):
        self.name.set("")
        set_text(self.output, "")
        self.status.set("Cleared.")

    # Keep what's on screen when the tool moves between a tab and a window.
    def save_state(self):
        return {"name": self.name.get()}

    def load_state(self, state):
        self.name.set(state.get("name", ""))


if __name__ == "__main__":
    from toolkit.app import ToolApp
    app = ToolApp("Template test", [TemplatePanel], size="600x400")
    app.open_tab(TemplatePanel)
    app.run()
