from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import Permission, User
from unittest.mock import patch
from apps.orders.models import Address, AdminWhatsApp, Order, OrderNotification
from apps.orders.management.commands.process_order_notifications import process_one_notification


class AccountAccessTests(TestCase):
    def test_profile_icon_destination_redirects_guest_to_real_login_page(self):
        response = self.client.get(reverse("accounts:dashboard"))
        expected = f"{reverse('accounts:login')}?next={reverse('accounts:dashboard')}"
        self.assertRedirects(response, expected)

    def test_profile_page_redirects_guest_to_login(self):
        response = self.client.get(reverse("accounts:profile"))
        expected = f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"
        self.assertRedirects(response, expected)

    def test_user_can_create_edit_and_delete_own_address(self):
        user = User.objects.create_user(username="customer", password="safe-password")
        self.client.force_login(user)
        payload = {
            "name": "عميل ميمو", "phone": "01012345678", "governorate": "القاهرة",
            "area": "المعادي", "address_line": "شارع 9", "building": "12",
            "floor": "3", "apartment": "8", "notes": "", "is_default": "on",
        }
        response = self.client.post(reverse("accounts:profile"), payload)
        self.assertRedirects(response, reverse("accounts:profile"))
        address = Address.objects.get(user=user)
        self.assertTrue(address.is_default)
        response = self.client.post(reverse("accounts:address_delete", args=[address.pk]))
        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertFalse(Address.objects.filter(pk=address.pk).exists())

    def test_user_cannot_delete_another_users_address(self):
        owner = User.objects.create_user(username="owner", password="safe-password")
        attacker = User.objects.create_user(username="attacker", password="safe-password")
        address = Address.objects.create(user=owner, name="Owner", phone="01012345678", governorate="Cairo", area="Maadi", address_line="Street")
        self.client.force_login(attacker)
        response = self.client.post(reverse("accounts:address_delete", args=[address.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Address.objects.filter(pk=address.pk).exists())

    def test_user_can_update_personal_details(self):
        user = User.objects.create_user(username="customer", password="safe-password", email="old@example.com")
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:profile"), {
            "save_profile": "1", "first_name": "Memo", "last_name": "Customer", "email": "new@example.com",
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        user.refresh_from_db()
        self.assertEqual(user.get_full_name(), "Memo Customer")
        self.assertEqual(user.email, "new@example.com")


class UserPhoneTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser("owner")
        self.manager = User.objects.create_user("manager", is_staff=True)
        self.manager.user_permissions.add(Permission.objects.get(codename="manage_orders"))
        self.customer = User.objects.create_user("buyer")
        self.client.force_login(self.owner)
        self.phone_url = reverse("dashboard:team_member_phone", args=[self.manager.pk])
        self.edit_url = reverse("admin:auth_user_change", args=[self.manager.pk])

    @patch("apps.orders.whatsapp.services.EvolutionAPIClient._post", return_value={"key": {"id": "new"}})
    def test_existing_admin_phone_used_for_next_order_without_changing_account(self, post):
        admins_url = reverse("dashboard:team") + "?admins=1"
        page = self.client.get(admins_url)
        self.assertContains(page, self.phone_url)
        self.assertNotContains(page, "buyer")
        self.assertContains(self.client.get(self.phone_url), "رقم الهاتف")
        response = self.client.post(self.phone_url + "?admins=1", {
            "whatsapp_number": "٠١٠١٢٣٤٥٦٧٨", "username": "changed", "is_superuser": "on",
        })
        self.assertRedirects(response, admins_url)
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.username, "manager")
        self.assertFalse(self.manager.is_superuser)
        self.assertTrue(self.manager.has_perm("orders.manage_orders"))
        self.assertEqual(self.manager.admin_whatsapp.number, "201012345678")
        self.assertContains(self.client.get(self.edit_url), "201012345678")
        self.client.post(reverse("dashboard:team_member_phone", args=[self.customer.pk]),
                         {"whatsapp_number": "01112345678"})
        order = Order.objects.create(customer_phone="01511111111", subtotal=120, grand_total=120)
        OrderNotification.queue_for_admins(order)
        self.assertEqual(order.notifications.get().recipient, self.manager)
        self.assertTrue(process_one_notification())
        self.assertEqual(post.call_args.args[1]["number"], "201012345678")
        self.assertFalse(process_one_notification())

    def test_django_user_editor_saves_phone_and_team_can_clear_it(self):
        self.assertContains(self.client.get(reverse("admin:auth_user_changelist")), "#id_whatsapp_number")
        response = self.client.post(self.edit_url, {
            "username": "manager", "is_active": "on", "is_staff": "on",
            "date_joined_0": "2026-01-01", "date_joined_1": "12:00:00",
            "user_permissions": [self.manager.user_permissions.get().pk],
            "whatsapp_number": "+201212345678", "_save": "Save",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AdminWhatsApp.eligible().get().number, "201212345678")
        self.assertContains(self.client.get(self.phone_url), "201212345678")
        self.client.post(self.phone_url, {"whatsapp_number": ""})
        self.assertFalse(AdminWhatsApp.objects.exists())

    def test_django_add_user_includes_phone_without_granting_access(self):
        url = reverse("admin:auth_user_add")
        self.assertContains(self.client.get(url), 'name="whatsapp_number"')
        response = self.client.post(url, {
            "username": "newmember", "usable_password": "false", "whatsapp_number": "01512345678",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(User.objects.get(username="newmember").admin_whatsapp.number, "201512345678")
        self.assertFalse(AdminWhatsApp.eligible().exists())

    def test_phone_editing_is_restricted_and_duplicates_rejected(self):
        AdminWhatsApp.objects.create(user=self.owner, number="201012345678")
        duplicate = self.client.post(self.phone_url, {"whatsapp_number": "01012345678"})
        self.assertContains(duplicate, "رقم واتساب مسجل لحساب آخر")
        self.manager.user_permissions.add(Permission.objects.get(codename="change_user"))
        self.client.force_login(self.manager)
        self.assertNotContains(self.client.get(self.edit_url), 'name="whatsapp_number"')
        self.assertEqual(self.client.post(self.phone_url, {"whatsapp_number": "01112345678"}).status_code, 403)
        self.assertFalse(AdminWhatsApp.objects.filter(user=self.manager).exists())
