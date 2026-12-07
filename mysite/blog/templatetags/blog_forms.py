from django import template

register = template.Library()


@register.simple_tag
def bootstrap_widget(field, css_class):
    current_class = field.field.widget.attrs.get("class", "")
    invalid_class = " is-invalid" if field.errors else ""
    return field.as_widget(attrs={"class": f"{current_class} {css_class}{invalid_class}".strip()})