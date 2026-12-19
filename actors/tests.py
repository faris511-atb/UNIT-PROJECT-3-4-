from django.urls import reverse

from actors.models import Actor
from main.testing import SiteTestCase, image


class ActorTests(SiteTestCase):
    def test_list_has_6_a_page(self):
        for n in range(7):
            Actor.objects.create(name=f"Actor {chr(65 + n)}", bio="An actor with a long career.", avatar=image())
        page = self.client.get(reverse("actors:all")).context["page_obj"]
        self.assertEqual((len(page), page.paginator.num_pages), (6, 2))

    def test_only_editors_add_actors(self):
        data = {"name": "Zendaya", "bio": "American actress and singer known for Dune.", "avatar": image()}
        self.client.force_login(self.make_user("sara"))
        self.assertEqual(self.client.post(reverse("actors:add"), data).status_code, 403)
        self.client.force_login(self.make_user("ed", group="Editors"))
        data["avatar"] = image()
        self.client.post(reverse("actors:add"), data)
        self.assertTrue(Actor.objects.filter(name="Zendaya").exists())
