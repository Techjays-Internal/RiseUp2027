"""Temperature helpers."""


def c_to_f(celsius):
    return round(celsius * 9 / 5 + 32, 1)


def f_to_c(fahrenheit):
    return round((fahrenheit - 32) * 5 / 9, 1)


def comfort(celsius):
    if celsius < 18:
        return "cold"
    if celsius > 26:
        return "hot"
    return "ok"


def average(readings):
    if not readings:
        raise ValueError("no readings")
    return round(sum(readings) / len(readings), 2)
