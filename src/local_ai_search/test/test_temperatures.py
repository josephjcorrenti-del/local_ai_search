import pytest

from local_ai_search.temperatures import temperatures_answer, temperatures_converted, unit_asked


@pytest.mark.parametrize(
    ("text", "unit"),
    [
        ("I use kelvin", "K"),
        ("can you give me that in Celsius please?", "C"),
        ("what is that in fahrenheit?", "F"),
        ("my oven is in celsius", "C"),
        ("celsius", "C"),
        ("what is kelvin?", None),
        ("who invented celsius", None),
        ("convert 300 kelvin to celsius", None),
        ("what is the melting point of iron in celsius?", None),
        ("is it kelvin or celsius?", None),
    ],
)
def test_who_only_names_a_unit_asks_for_it(text, unit):
    assert unit_asked(text) == unit


@pytest.mark.parametrize(
    ("given", "to", "shown"),
    [
        ("Bake at 375\u00b0F.", "K", "Bake at 375\u00b0F (464 K)."),
        ("at 375 degrees Fahrenheit [1]", "C", "at 375 degrees Fahrenheit (191\u00b0C) [1]"),
        ("350-375\u00b0F", "C", "350-375\u00b0F (177\u2013191\u00b0C)"),
        ("between 75\u00b0F (24\u00b0C) and 80\u00b0F (27\u00b0C)", "K",
         "between 75\u00b0F / 297 K (24\u00b0C) and 80\u00b0F / 300 K (27\u00b0C)"),
        ("220C/200C Fan/Gas 7", "F", "220C (428\u00b0F)/200C (392\u00b0F) Fan/Gas 7"),
        ("57.85 degrees C", "K", "57.85 degrees C (331.0 K)"),
        ("190\u00b0C/375\u00b0F", "F", "190\u00b0C/375\u00b0F"),
        ("2 C flour, 12 cups, 3 K people", "K", None),
    ],
)
def test_temperatures_get_the_unit(given, to, shown):
    assert temperatures_converted(given, to) == shown


def test_one_unit_after_another():
    first = temperatures_answer("I use kelvin", "Bake at 375\u00b0F.")
    assert first == "The same with the temperatures in kelvin:\n\nBake at 375\u00b0F (464 K)."
    second = temperatures_answer("and in celsius", first)
    assert second.startswith("The same with the temperatures in Celsius:\n\nBake at 375\u00b0F / 191\u00b0C (464 K)")
    assert "already" in temperatures_answer("celsius please", second)
    assert temperatures_answer("I use kelvin", "Mix it.") is None
    assert temperatures_answer("I like it", "Bake at 375\u00b0F.") is None
