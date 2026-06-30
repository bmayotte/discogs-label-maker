"""
Avery label template definitions.
All measurements in inches, converted to points (1 inch = 72 points) at render time.
"""

TEMPLATES = {
    "presta_94207": {
        "name": "Presta 94207 (2\" × 4\")",
        "page_size": "letter",
        "label_w": 4.0,
        "label_h": 2.0,
        "cols": 2,
        "rows": 5,
        "margin_left_right": 0.156,
        "margin_top_bottom": 0.5,
        "max_tracks": 8,
    },
    "avery_5160": {
        "name": "Avery 5160 (1\" × 2⅝\")",
        "page_size": "letter",
        "label_w": 2.625,
        "label_h": 1.0,
        "cols": 3,
        "rows": 10,
        "margin_left_right": 0.1875,
        "margin_top_bottom": 0.5,
        "max_tracks": 3,
    },
    "avery_5163": {
        "name": "Avery 5163 (2\" × 4\")",
        "page_size": "letter",
        "label_w": 4.0,
        "label_h": 2.0,
        "cols": 2,
        "rows": 5,
        "margin_left_right": 0.156,
        "margin_top_bottom": 0.5,
        "max_tracks": 8,
    },
    "avery_5164": {
        "name": "Avery 5164 (3⅓\" × 4\")",
        "page_size": "letter",
        "label_w": 4.0,
        "label_h": 3.333,
        "cols": 2,
        "rows": 3,
        "margin_left_right": 0.156,
        "margin_top_bottom": 0.5,
        "max_tracks": 12,
    },
    "avery_8163": {
        "name": "Avery 8163 (2\" × 4\") Inkjet",
        "page_size": "letter",
        "label_w": 4.0,
        "label_h": 2.0,
        "cols": 2,
        "rows": 5,
        "margin_left_right": 0.156,
        "margin_top_bottom": 0.5,
        "max_tracks": 8,
    },
}


def get_template(template_id: str) -> dict:
    return TEMPLATES.get(template_id, TEMPLATES["presta_94207"])


def list_templates() -> list[dict]:
    return [{"id": k, "name": v["name"]} for k, v in TEMPLATES.items()]
