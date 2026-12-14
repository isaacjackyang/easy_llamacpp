"""Exercise the Tk monitor with local fixtures. No service, clipboard or layout writes."""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Monitor as m


def main():
    root = m.tk.Tk()
    errors = []
    root.report_callback_exception = lambda *args: errors.append(args)
    try:
        with patch.object(m.MonitorApp, "refresh"), patch.object(m, "load_card_order", return_value=m.DEFAULT_CARD_ORDER[:]):
            app = m.MonitorApp(root)
        app.auto_refresh.set(False)
        app._finish_refresh(None, RuntimeError("offline"))
        assert "F5" in app.status_text.get()
        assert app.card_widgets["llama"]["start"].instate(["disabled"])
        with patch.multiple(m, get_process_rows=lambda: [], get_listener_rows=lambda: [],
                            read_json_file=lambda _: None, read_text_tail=lambda *a, **k: [],
                            tcp_probe=lambda *a: "offline", http_probe=lambda url: "offline"):
            sample = m.collect_snapshot()
        service = sample["services"][0]
        service["details"].append(m.detail("命令列", "test --model a", "Command"))
        service["summary_zh"] = "模型與上下文" * 16
        app._finish_refresh(sample, None)
        assert "offline" not in app.status_text.get()
        assert str(app.count_labels["down"]["text"]) == "6"
        card = app.card_widgets["llama"]
        for size, columns in (("1280x840", 3), ("950x750", 2), ("620x480", 1)):
            root.geometry(size)
            for lang in ("zh", "en", "both"):
                app.language_mode.set(lang)
                app._change_language()
                for mode in ("compact", "detailed"):
                    app.display_mode.set(mode)
                    app._render_snapshot()
                    root.update()
                    assert app.current_columns == columns
                    assert card["body"].winfo_ismapped() == (mode == "detailed")
                    assert app.canvas.winfo_height() >= 150
                    assert bool(app.more.winfo_ismapped()) == (columns == 1)
                    for widgets in app.card_widgets.values():
                        for name in ("start", "stop", "copy", "title", "badge", "drag"):
                            widget = widgets[name]
                            assert widget.winfo_ismapped(), (size, lang, name)
                            assert widget.winfo_width() >= widget.winfo_reqwidth(), (size, lang, name)
        app.display_mode.set("compact")
        app._render_snapshot()
        with patch.object(root, "clipboard_clear"), patch.object(root, "clipboard_append") as copied:
            card["copy"].invoke()
            copied.assert_called_once_with("test --model a")
        service["details"].pop()
        app._render_snapshot()
        assert card["copy"].instate(["disabled"])
        app._on_card_drag_start("llama")
        target = app.card_widgets["dashboard"]["frame"]
        app._drag_motion(SimpleNamespace(x_root=target.winfo_rootx()+2, y_root=target.winfo_rooty()+2))
        with patch.object(m, "save_card_order") as save:
            app._on_card_drag_end()
            save.assert_called_once_with(app.card_order)
        assert app.card_order[:2] == ["dashboard", "llama"]
        assert not errors, errors
        print("PASS: monitor layout, translations, compact commands, drag order and refresh recovery")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
