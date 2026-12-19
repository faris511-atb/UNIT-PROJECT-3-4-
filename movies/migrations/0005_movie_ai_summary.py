# The AI summary of a movie's reviews

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("movies", "0004_review_updated_at_review_user_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="movie",
            name="ai_summary",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="movie",
            name="ai_summary_count",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
