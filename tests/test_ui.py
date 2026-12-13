from streamlit.testing.v1 import AppTest


def test_demo():
    app = AppTest.from_file("../src/app.py", default_timeout=45).run()
    app.toggle[0].set_value(True).run()
    next(b for b in app.button if b.label == "Run squad").click().run()
    assert not app.exception
    assert "CONVERGED" in app.success[0].value
    assert len(app.session_state["events"]) == 5
    assert not app.session_state["events"][2][1].tests_passed
