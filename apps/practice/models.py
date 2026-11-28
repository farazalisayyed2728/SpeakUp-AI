from django.db import models
from django.utils.text import slugify


class PracticeMode(models.Model):
    class Theme(models.TextChoices):
        VIOLET = "violet", "Violet"
        TEAL = "teal", "Teal"
        ROSE = "rose", "Rose"
        AMBER = "amber", "Amber"
        BLUE = "blue", "Blue"
        GREEN = "green", "Green"
        INDIGO = "indigo", "Indigo"

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=100)
    blurb = models.CharField(max_length=250)
    theme = models.CharField(max_length=16, choices=Theme.choices, default=Theme.VIOLET)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class PracticePrompt(models.Model):
    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    mode = models.ForeignKey(PracticeMode, on_delete=models.CASCADE, related_name="prompts")
    text = models.CharField(max_length=500)
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["mode__sort_order", "sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["mode", "text"], name="practice_prompt_mode_text_uniq")
        ]

    def __str__(self):
        return f"{self.mode}: {self.text[:60]}"
