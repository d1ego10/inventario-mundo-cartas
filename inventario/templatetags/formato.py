from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django import template

register = template.Library()


@register.filter
def pesos(valor):
    """
    Muestra un monto en pesos chilenos con punto de miles: 27000 -> $27.000
    Solo cambia cómo se ve; el valor guardado y los cálculos no cambian.
    """
    if valor is None or valor == "":
        return "$0"

    try:
        numero = Decimal(str(valor)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return valor

    signo = "-" if numero < 0 else ""
    texto = f"{abs(int(numero)):,}".replace(",", ".")

    return f"{signo}${texto}"
