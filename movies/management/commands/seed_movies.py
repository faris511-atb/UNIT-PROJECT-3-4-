"""Add the 10 sample movies with their posters, gallery images, cast (with avatars) and a few reviews:

    python manage.py seed_movies

The images are inside the project (movies/seed_images/ and actors/seed_images/), so no internet is needed.
To use your own images, put them in the same folders with the same names (any of .jpg .jpeg .png .webp):
  movies/seed_images/posters/inception.png      movies/seed_images/gallery/inception-1.jpg, inception-2.jpg ... (up to 10)
  actors/seed_images/avatars/tom-hanks.jpg
then run:  python manage.py seed_movies --reset
Movies and actors that already exist (same name) are not added again.
Add --reset to delete all the movies and actors first:  python manage.py seed_movies --reset
It also runs seed_cinemas (the cinemas in Riyadh and the showtimes of the next 7 days).
"""

from datetime import timedelta
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from main import seed_media
from actors.models import Actor
from movies.models import GALLERY_MAX_IMAGES, Movie, MovieImage, Review

BASE = Path(__file__).resolve().parents[3]
POSTERS = "movies/seed_images/posters"            # relative paths: local folders or Cloudinary (main/seed_media.py)
GALLERY = "movies/seed_images/gallery"
AVATARS = "actors/seed_images/avatars"

ACTORS = {
    "Leonardo DiCaprio": "American actor and film producer. He became a star with Titanic and later won the Academy Award for Best Actor for The Revenant. He has made several films with director Martin Scorsese.",
    "Joseph Gordon-Levitt": "American actor who started acting as a child. He is known for (500) Days of Summer, Inception and Looper.",
    "Elliot Page": "Canadian actor who was nominated for an Academy Award for Juno. He also starred in Inception and the series The Umbrella Academy.",
    "Tom Hardy": "English actor known for playing tough, intense characters, such as Max in Mad Max: Fury Road and Bane in The Dark Knight Rises.",
    "Michael Caine": "English actor with a career of more than 60 years. He won two Academy Awards and appeared in many Christopher Nolan films, including The Dark Knight, Inception and Interstellar.",
    "Christian Bale": "Welsh-born English actor famous for changing his body for his roles. He played Batman in Christopher Nolan's trilogy and won an Academy Award for The Fighter.",
    "Heath Ledger": "Australian actor who played the Joker in The Dark Knight, a role that won him an Academy Award after his death in 2008. He also starred in Brokeback Mountain.",
    "Gary Oldman": "English actor known for playing very different characters. He was Commissioner Gordon in the Batman trilogy and won an Academy Award as Winston Churchill in Darkest Hour.",
    "Matthew McConaughey": "American actor from Texas. He won the Academy Award for Best Actor for Dallas Buyers Club and starred in Interstellar and the series True Detective.",
    "Anne Hathaway": "American actress who started with The Princess Diaries. She won an Academy Award for Les Misérables and starred in The Devil Wears Prada and Interstellar.",
    "Jessica Chastain": "American actress known for Zero Dark Thirty and Interstellar. She won the Academy Award for Best Actress for The Eyes of Tammy Faye.",
    "Kate Winslet": "English actress who became famous around the world as Rose in Titanic. She won the Academy Award for Best Actress for The Reader.",
    "Billy Zane": "American actor known for playing Cal Hockley, Rose's rich fiancé in Titanic, and for the title role in The Phantom.",
    "Russell Crowe": "Actor born in New Zealand who grew up in Australia. He won the Academy Award for Best Actor for Gladiator and also starred in A Beautiful Mind.",
    "Joaquin Phoenix": "American actor who played the emperor Commodus in Gladiator. He won the Academy Award for Best Actor for Joker.",
    "Connie Nielsen": "Danish actress who played Lucilla in Gladiator. She later played Hippolyta, Wonder Woman's mother, in the DC films.",
    "Tom Hanks": "American actor and one of the most loved stars in Hollywood. He won two Academy Awards in a row, for Philadelphia and Forrest Gump, and is the voice of Woody in Toy Story.",
    "Robin Wright": "American actress who played Jenny in Forrest Gump and Princess Buttercup in The Princess Bride. She also starred in the series House of Cards.",
    "Gary Sinise": "American actor who played Lieutenant Dan in Forrest Gump, a role that earned him an Oscar nomination. He also starred in Apollo 13.",
    "Tim Allen": "American actor and comedian, star of the TV series Home Improvement. He is the voice of Buzz Lightyear in the Toy Story films.",
    "Bradley Cooper": "American actor and director. He became famous with The Hangover, later starred in Silver Linings Playbook and directed A Star Is Born.",
    "Ed Helms": "American actor and comedian, known as Andy Bernard in the series The Office and as Stu in The Hangover films.",
    "Zach Galifianakis": "American comedian and actor, known for playing Alan in The Hangover films and for his comedy show Between Two Ferns.",
    "Heather Langenkamp": "American actress who played Nancy Thompson, the brave hero of A Nightmare on Elm Street.",
    "Johnny Depp": "American actor who made his film debut in A Nightmare on Elm Street. He is known for Edward Scissorhands and for playing Jack Sparrow in Pirates of the Caribbean.",
    "Robert Englund": "American actor best known for playing the villain Freddy Krueger in the A Nightmare on Elm Street films.",
    "Emily Blunt": "English actress known for The Devil Wears Prada, Edge of Tomorrow and Oppenheimer. She starred in A Quiet Place with her husband, John Krasinski.",
    "John Krasinski": "American actor and director, known as Jim Halpert in The Office. He directed, co-wrote and starred in A Quiet Place.",
    "Millicent Simmonds": "American deaf actress who played Regan, the deaf daughter in A Quiet Place. Her first film was Wonderstruck.",
}

# Added in this order. Reviews: (score, text, days ago)
MOVIES = [
    {
        "title": "A Nightmare on Elm Street", "slug": "a-nightmare-on-elm-street", "year": 1984,
        "category": "horror", "age_rating": "16+",
        "description": "Teenagers on Elm Street start having the same terrible dream about a burned man with knives on his glove. When they begin to die in their sleep, Nancy realizes she must stay awake and face him herself.",
        "cast": ["Heather Langenkamp", "Johnny Depp", "Robert Englund"],
        "reviews": [(4, "A classic! The idea that you are not safe even in your dreams is still scary today.", 20),
                    (3, "Some parts look old now, but the story and the music still work.", 9)],
    },
    {
        "title": "Forrest Gump", "slug": "forrest-gump", "year": 1994, "category": "drama", "age_rating": "PG",
        "description": "Sitting on a bench at a bus stop, Forrest Gump, a kind man from Alabama, tells strangers the story of his life. Without planning it, he finds himself in big moments of American history, while he never stops loving his childhood friend Jenny.",
        "cast": ["Tom Hanks", "Robin Wright", "Gary Sinise"],
        "reviews": [(5, "A beautiful and simple story. Tom Hanks is perfect in this role.", 18),
                    (5, "I laughed and cried in the same movie. A must watch for the whole family.", 6)],
    },
    {
        "title": "Toy Story", "slug": "toy-story", "year": 1995, "category": "animation", "age_rating": "G",
        "description": "Woody, a cowboy doll, is the favorite toy of a boy named Andy, until a shiny new space ranger, Buzz Lightyear, arrives on Andy's birthday. When the two rivals get lost outside the house, they must work together to find their way back. It was the first feature film made fully with computer animation.",
        "cast": ["Tom Hanks", "Tim Allen"],
        "reviews": [(5, "Watched it as a kid and again with my kids. Still funny and still sweet.", 15),
                    (4, "Great friendship story, the jokes work for adults too.", 4)],
    },
    {
        "title": "Titanic", "slug": "titanic", "year": 1997, "category": "romance", "age_rating": "13+",
        "description": "In 1912, Rose, a young woman from a rich family, meets Jack, a poor artist, on the first voyage of the Titanic. They fall in love across class lines only days before the ship hits an iceberg in the North Atlantic.",
        "cast": ["Leonardo DiCaprio", "Kate Winslet", "Billy Zane"],
        "reviews": [(5, "Epic love story with an unforgettable ending. The ship scenes are amazing.", 14),
                    (4, "A bit long, but every minute of the last hour is worth it.", 3)],
    },
    {
        "title": "Gladiator", "slug": "gladiator", "year": 2000, "category": "action", "age_rating": "16+",
        "description": "Maximus, a loyal Roman general, is betrayed when the emperor's son Commodus takes the throne. Sold into slavery, he becomes a gladiator and fights his way to the arena of Rome to take his revenge.",
        "cast": ["Russell Crowe", "Joaquin Phoenix", "Connie Nielsen"],
        "reviews": [(5, "The fights, the music and Russell Crowe — everything in this movie is strong.", 12),
                    (4, "Great story of revenge and honor. Joaquin Phoenix is a perfect villain.", 2)],
    },
    {
        "title": "The Dark Knight", "slug": "the-dark-knight", "year": 2008, "category": "action", "age_rating": "13+",
        "description": "Batman, Lieutenant Gordon and district attorney Harvey Dent work together to clean Gotham City of crime. Their plan starts to work, until the Joker, a criminal who only wants chaos, pushes the city and its heroes to their limits.",
        "cast": ["Christian Bale", "Heath Ledger", "Michael Caine", "Gary Oldman"],
        "reviews": [(5, "The best superhero movie ever made. Heath Ledger's Joker is legendary.", 11),
                    (5, "Dark, smart and full of tension from start to end.", 5),
                    (4, "Amazing movie, only the ending felt a little long.", 1)],
    },
    {
        "title": "The Hangover", "slug": "the-hangover", "year": 2009, "category": "comedy", "age_rating": "18+",
        "description": "Three friends wake up in a Las Vegas hotel room with no memory of the night before, two days before their friend's wedding, and the groom is missing. They have to follow the clues of a wild night to find him in time.",
        "cast": ["Bradley Cooper", "Ed Helms", "Zach Galifianakis"],
        "reviews": [(4, "Very funny! Zach Galifianakis steals every scene.", 10),
                    (3, "Good for a laugh with friends, but not for everyone.", 7)],
    },
    {
        "title": "Inception", "slug": "inception", "year": 2010, "category": "scifi", "age_rating": "13+",
        "description": "Dom Cobb is a thief who steals secrets by entering people's dreams. He is offered a way back home if he can do the opposite: plant an idea in a businessman's mind. His team must go into dreams inside dreams, where time slows down and one mistake could leave them lost forever.",
        "cast": ["Leonardo DiCaprio", "Joseph Gordon-Levitt", "Elliot Page", "Tom Hardy", "Michael Caine"],
        "reviews": [(5, "A movie that makes you think for days. The ending is still discussed today!", 16),
                    (5, "Smart story, great action and one of the best soundtracks ever.", 8),
                    (4, "You need to focus to follow it, but it pays off.", 0)],
    },
    {
        "title": "Interstellar", "slug": "interstellar", "year": 2014, "category": "scifi", "age_rating": "13+",
        "description": "With crops dying and dust storms covering the Earth, former pilot Cooper joins a secret mission through a wormhole near Saturn. His team searches for a new home for humanity, while time on Earth runs faster than time for them and his daughter grows up without him.",
        "cast": ["Matthew McConaughey", "Anne Hathaway", "Jessica Chastain", "Michael Caine"],
        "reviews": [(5, "Beautiful and emotional. The scenes in space are breathtaking.", 13),
                    (5, "A story about a father and his daughter hidden inside a space movie. I loved it.", 3)],
    },
    {
        "title": "A Quiet Place", "slug": "a-quiet-place", "year": 2018, "category": "horror", "age_rating": "13+",
        "description": "In a world taken over by creatures that hunt by sound, the Abbott family lives on a farm in complete silence. They talk in sign language and walk barefoot on sand paths, but a baby on the way makes staying quiet harder than ever.",
        "cast": ["Emily Blunt", "John Krasinski", "Millicent Simmonds"],
        "reviews": [(4, "So much tension with almost no talking. Very creative idea.", 17),
                    (4, "Emily Blunt is amazing. I held my breath the whole time.", 1)],
    },
]


IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")


def slugify_name(name: str) -> str:
    """"Joseph Gordon-Levitt" -> "joseph-gordon-levitt" """
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-").replace("--", "-")


def find_image(folder: str, stem: str) -> str:
    """inception -> "<folder>/inception.jpg" (or .jpeg / .png / .webp), local or on Cloudinary (main/seed_media.py)."""
    return seed_media.find(folder, stem)


def gallery_files(slug: str) -> list[str]:
    """inception-1.jpg, inception-2.png, ... in number order (up to GALLERY_MAX_IMAGES)."""
    files = [f for f in seed_media.starting_with(GALLERY, f"{slug}-")
             if Path(f).stem.rsplit("-", 1)[1].isdigit()]
    files.sort(key=lambda f: int(Path(f).stem.rsplit("-", 1)[1]))
    return files[:GALLERY_MAX_IMAGES]


class Command(BaseCommand):
    help = "Add the 10 sample movies with their images, cast and reviews (--reset deletes everything first)"

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete all the movies and actors first")

    def handle(self, *args, **options):
        if options["reset"]:
            for movie in Movie.objects.all():
                for picture in movie.gallery.all():
                    picture.image.delete(save=False)
                movie.featured_image.delete(save=False)
            Movie.objects.all().delete()          # CASCADE also deletes their reviews and gallery rows
            for actor in Actor.objects.all():
                actor.avatar.delete(save=False)
            Actor.objects.all().delete()
            self.stdout.write("All movies and actors deleted.")

        actors = self.add_actors()

        added = 0
        for item in MOVIES:
            existing = Movie.objects.filter(title=item["title"]).first()
            if existing:
                self.stdout.write(f"- {item['title']}: already added")
                continue
            movie = Movie(
                title=item["title"], description=item["description"], release_year=item["year"],
                category=item["category"], age_rating=item["age_rating"],
            )
            seed_media.attach(movie.featured_image, find_image(POSTERS, item["slug"]))   # media/ or Cloudinary
            movie.save()
            # ManyToMany: .set() links the movie to its cast (after the movie is saved and has an id)
            movie.cast.set([actors[name] for name in item["cast"]])

            for path in gallery_files(item["slug"]):
                picture = MovieImage(movie=movie)
                seed_media.attach(picture.image, path)
                picture.save()

            for score, text, days_ago in item["reviews"]:
                review = Review.objects.create(movie=movie, score=score, text=text)
                # auto_now_add sets "now": move the sample reviews back in time so they look real
                Review.objects.filter(id=review.id).update(
                    created_at=timezone.now() - timedelta(days=days_ago, hours=score * 2))
            added += 1
            self.stdout.write(self.style.SUCCESS(f"+ {item['title']}"))

        self.stdout.write(self.style.SUCCESS(f"Done: {added} movies added, {Actor.objects.count()} actors on the site."))

        # The cinemas, halls and showtimes of the next 7 days (to book tickets)
        call_command("seed_cinemas", reset=options["reset"])
        call_command("seed_food", reset=options["reset"])

    def add_actors(self) -> dict:
        """Add the actors with their avatars (once), and return {name: actor}."""
        actors = {}
        for name, bio in ACTORS.items():
            actor = Actor.objects.filter(name=name).first()
            if actor is None:
                actor = Actor(name=name, bio=bio)
                seed_media.attach(actor.avatar, find_image(AVATARS, slugify_name(name)))   # media/ or Cloudinary
                actor.save()
            actors[name] = actor
        return actors
