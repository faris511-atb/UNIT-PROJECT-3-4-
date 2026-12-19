from django.urls import reverse

from food.models import MenuItem
from main.testing import SiteTestCase, image


class MenuPermissionTests(SiteTestCase):
    def setUp(self):
        super().setUp()
        self.item = MenuItem.objects.create(category="snacks", name="Nachos", description="With cheese", image=image(),
                                            price=20)
        self.hidden = MenuItem.objects.create(category="snacks", name="Old Chips", description="Gone", image=image(),
                                              price=10, is_available=False)

    def test_visitors_see_only_available_items_and_no_edit_links(self):
        response = self.client.get(reverse("food:menu"))
        self.assertContains(response, "Nachos")
        self.assertNotContains(response, "Old Chips")
        self.assertNotContains(response, reverse("food:edit", args=[self.item.id]))

    def test_menu_staff_sees_everything(self):
        self.client.force_login(self.make_user("ed", is_staff=True, perms=[
            "food.view_menuitem", "food.add_menuitem", "food.change_menuitem", "food.delete_menuitem"]))
        response = self.client.get(reverse("food:menu"))
        self.assertContains(response, "Old Chips")
        self.assertContains(response, reverse("food:edit", args=[self.item.id]))

    def test_has_perm_checks_edit_and_delete(self):
        self.client.force_login(self.make_user("sara"))
        self.assertEqual(self.client.get(reverse("food:edit", args=[self.item.id])).status_code, 403)
        self.assertEqual(self.client.post(reverse("food:delete", args=[self.item.id])).status_code, 403)
        self.assertTrue(MenuItem.objects.filter(id=self.item.id).exists())

    def test_sizes_prices_must_go_up(self):
        self.client.force_login(self.make_user("ed", is_staff=True, perms=[
            "food.view_menuitem", "food.add_menuitem", "food.change_menuitem", "food.delete_menuitem"]))
        response = self.client.post(reverse("food:add"), {
            "category": "popcorn", "name": "Test Popcorn", "description": "Salty", "image": image(),
            "has_sizes": "on", "price_small": 30, "price": 20, "price_large": 40, "is_available": "on", "position": 1})
        self.assertIn("price", response.context["form"].errors)
