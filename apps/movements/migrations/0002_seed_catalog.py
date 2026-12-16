from django.db import migrations


CATEGORIES = [
    ("Fuerza", "strength", "Sentadillas, peso muerto, presses y trabajo de fuerza.", 10),
    ("Halterofilia", "weightlifting", "Snatch, clean & jerk y sus variantes.", 20),
    ("Gimnasia", "gymnastics", "Movimientos con peso corporal y habilidades.", 30),
    ("Acondicionamiento", "conditioning", "Cardio, saltos, remo, bicicleta y metabólico.", 40),
]

MOVEMENTS = [
    {
        "name": "Deadlift",
        "slug": "deadlift",
        "category": "strength",
        "description": "Peso muerto convencional. Registra tu mejor serie por número de repeticiones.",
    },
    {
        "name": "Back Squat",
        "slug": "back-squat",
        "category": "strength",
        "description": "Sentadilla trasera. Registra tu mejor serie por número de repeticiones.",
    },
]


def seed_catalog(apps, schema_editor):
    MovementCategory = apps.get_model("movements", "MovementCategory")
    Movement = apps.get_model("movements", "Movement")

    categories = {}
    for name, slug, description, sort_order in CATEGORIES:
        category, _ = MovementCategory.objects.update_or_create(
            slug=slug,
            defaults={
                "name": name,
                "description": description,
                "sort_order": sort_order,
            },
        )
        categories[slug] = category

    for data in MOVEMENTS:
        Movement.objects.update_or_create(
            slug=data["slug"],
            defaults={
                "owner": None,
                "name": data["name"],
                "category": categories[data["category"]],
                "measurement_type": "LOAD",
                "description": data["description"],
                "is_system": True,
                "is_active": True,
                "is_shared": False,
            },
        )


def remove_catalog(apps, schema_editor):
    Movement = apps.get_model("movements", "Movement")
    MovementCategory = apps.get_model("movements", "MovementCategory")
    Movement.objects.filter(slug__in=[m["slug"] for m in MOVEMENTS]).delete()
    MovementCategory.objects.filter(slug__in=[c[1] for c in CATEGORIES]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("movements", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_catalog, remove_catalog),
    ]
