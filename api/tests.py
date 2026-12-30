import os
import uuid
from datetime import timedelta
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from allauth.account.models import EmailAddress
from allauth.account.signals import user_signed_up
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.signals import social_account_updated
from .models import EmailOTP, MarketPrice, ShoppingListItem, UserProfile
from .storage import upload_image_to_neon


class EmailLoginTests(APITestCase):
	def test_login_accepts_email_when_username_is_different(self):
		user_model = get_user_model()
		email = 'student@example.com'
		user_model.objects.create_user(
			username='campusbite_student',
			email=email,
			password='TestPassword123!',
		)
		user = user_model.objects.get(username='campusbite_student')
		EmailAddress.objects.create(
			user=user,
			email=email,
			primary=True,
			verified=True,
		)

		response = self.client.post(
			'/api/v1/auth/login/',
			{'email': email, 'password': 'TestPassword123!'},
			format='json',
		)

		self.assertEqual(response.status_code, 200)
		access_token = response.cookies.get('access-token')
		self.assertIsNotNone(access_token)

		user_response = self.client.get(
			'/api/v1/auth/user/',
			HTTP_AUTHORIZATION=f'Bearer {access_token.value}',
		)
		self.assertEqual(user_response.status_code, 200)


@override_settings(
	EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
	FRONTEND_URL='https://campus-bite.example',
	CELERY_TASK_ALWAYS_EAGER=True,
	CELERY_TASK_EAGER_PROPAGATES=True,
)
class PasswordResetFlowTests(APITestCase):
	def test_reset_email_links_to_frontend_confirmation_page(self):
		user = get_user_model().objects.create_user(
			username='reset_student',
			email='reset@example.com',
			password='TestPassword123!',
		)

		with self.captureOnCommitCallbacks(execute=True):
			response = self.client.post(
				'/api/v1/auth/password/reset/',
				{'email': user.email},
				format='json',
			)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(len(mail.outbox), 1)
		self.assertIn(
			'https://campus-bite.example/reset-password?uid=',
			mail.outbox[0].body,
		)
		self.assertIn('&token=', mail.outbox[0].body)
		self.assertEqual(len(mail.outbox[0].alternatives), 1)
		html_body, content_type = mail.outbox[0].alternatives[0]
		self.assertEqual(content_type, 'text/html')
		self.assertIn('Reset your password', html_body)
		self.assertIn('Campus Bite', html_body)
		self.assertIn('https://campus-bite.example/campus-bite-logo.jpeg', html_body)
		self.assertIn('href="https://campus-bite.example/reset-password?uid=', html_body)


class BackendModelAndProfileTests(APITestCase):
	def setUp(self):
		self.user = get_user_model().objects.create_user(
			username='profile_student',
			email='profile@example.com',
			password='TestPassword123!',
		)
		self.client.force_authenticate(self.user)

	def test_profile_endpoint_creates_profile_and_supports_patch(self):
		profile = UserProfile.objects.get(user=self.user)
		self.assertEqual(profile.diet_goal, 'remain_fit')
		self.assertEqual(profile.budget_period, 'weekly')
		self.assertEqual(profile.budget_price, 35000)
		self.assertEqual(profile.allergies, [])
		self.assertEqual(profile.favorite_foods, [])

		response = self.client.get('/api/v1/profile/')
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['email'], self.user.email)
		self.assertIsNotNone(response.data['user_id'])
		self.assertIsNotNone(UserProfile.objects.filter(user=self.user).first())

	def test_csrf_endpoint_returns_token_and_sets_cookie(self):
		csrf_client = APIClient(enforce_csrf_checks=True)
		csrf_client.force_login(self.user)

		response = csrf_client.get('/api/v1/csrf/')

		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.data['csrfToken'])
		self.assertIn('csrftoken', response.cookies)
		csrf_token = response.data['csrfToken']

		response = csrf_client.patch(
			'/api/v1/profile/',
			{'full_name': 'Campus Bite'},
			format='json',
		)
		self.assertEqual(response.status_code, 403)

		response = csrf_client.patch(
			'/api/v1/profile/',
			{'full_name': 'Campus Bite'},
			format='json',
			HTTP_X_CSRFTOKEN=csrf_token,
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['full_name'], 'Campus Bite')

	def test_profile_endpoint_updates_full_name(self):
		response = self.client.patch(
			'/api/v1/profile/',
			{'full_name': 'Campus Bite'},
			format='json',
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['full_name'], 'Campus Bite')
		self.user.refresh_from_db()
		self.assertEqual(self.user.first_name, 'Campus')
		self.assertEqual(self.user.last_name, 'Bite')

	def test_profile_preferences_defaults_and_tag_normalization(self):
		response = self.client.get('/api/v1/profile/')
		self.assertEqual(response.data['diet_goal'], 'remain_fit')
		self.assertEqual(response.data['budget_period'], 'weekly')
		self.assertEqual(response.data['budget_price'], 35000)
		self.assertEqual(response.data['daily_budget'], 5000)

		response = self.client.patch(
			'/api/v1/profile/',
			{
				'budget_period': 'monthly',
				'budget_price': 30000,
				'allergies': ['Peanuts', ' peanuts ', 'Lactose'],
				'favorite_foods': ['Eggs', 'Beans'],
			},
			format='json',
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['daily_budget'], 1000)
		self.assertEqual(response.data['allergies'], ['Peanuts', 'Lactose'])

		invalid_response = self.client.patch(
			'/api/v1/profile/',
			{'allergies': ['']},
			format='json',
		)
		self.assertEqual(invalid_response.status_code, 400)

	def test_shopping_list_create_sync_and_delete_are_user_scoped(self):
		client_id = uuid.uuid4()
		response = self.client.post(
			'/api/v1/shopping-list/',
			{
				'client_id': str(client_id),
				'item_name': 'Beans',
				'quantity': 2,
				'unit': 'kg',
				'estimated_price': 5000,
			},
			format='json',
		)
		self.assertEqual(response.status_code, 201)
		self.assertEqual(response.data['quantity'], 2)
		self.assertEqual(ShoppingListItem.objects.get(client_id=client_id).user, self.user)

		response = self.client.post(
			'/api/v1/shopping-list/sync/',
			{
				'items': [{
					'client_id': str(client_id),
					'item_name': 'Beans',
					'quantity': 2,
					'unit': 'kg',
					'estimated_price': 5000,
					'is_bought': True,
				}],
			},
			format='json',
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(len(response.data), 1)
		self.assertTrue(response.data[0]['is_bought'])
		self.assertEqual(ShoppingListItem.objects.filter(user=self.user, client_id=client_id).count(), 1)

		other_user = get_user_model().objects.create_user(
			username='another_student',
			email='another@example.com',
			password='TestPassword123!',
		)
		other_item = ShoppingListItem.objects.create(
			client_id=client_id,
			user=other_user,
			item_name='Other beans',
			unit='kg',
		)
		self.assertEqual(self.client.get(f'/api/v1/shopping-list/{other_item.id}/').status_code, 404)

		response = self.client.post(
			'/api/v1/shopping-list/sync/',
			{'items': [{'client_id': str(client_id), 'is_deleted': True}]},
			format='json',
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data, [])
		self.assertTrue(ShoppingListItem.objects.filter(pk=other_item.pk).exists())

	def test_email_otp_generation_matches_four_digit_field(self):
		otp = EmailOTP.generate_for_user(self.user)
		self.assertEqual(len(otp.code), 4)
		self.assertTrue(otp.code.isdigit())

	def test_market_price_string_uses_item_name(self):
		item = MarketPrice.objects.create(
			item_name='Beans',
			price='2500.00',
			quantity=1,
			unit='kg',
		)
		self.assertIn('Beans', str(item))

	def test_market_price_search_and_category_filters(self):
		MarketPrice.objects.create(item_name='Beans', category='proteins', price='2500.00', unit='kg')
		MarketPrice.objects.create(item_name='Rice', category='grains', price='3000.00', unit='kg')

		response = self.client.get('/api/v1/market-prices/?search=bean&category=proteins')

		self.assertEqual(response.status_code, 200)
		self.assertEqual([item['item_name'] for item in response.data], ['Beans'])

	def test_patch_of_global_market_price_creates_user_override(self):
		default = MarketPrice.objects.create(
			item_name='Beans',
			category='proteins',
			price='2500.00',
			unit='kg',
		)

		response = self.client.patch(
			f'/api/v1/market-prices/{default.id}/',
			{'price': '2800.00'},
			format='json',
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['price'], '2800.00')
		override = MarketPrice.objects.get(user=self.user, parent_item=default)
		self.assertEqual(override.price, 2800)
		default.refresh_from_db()
		self.assertEqual(default.price, 2500)

	def test_superuser_command_uses_the_same_fallback_username_for_lookup_and_create(self):
		with patch.dict(os.environ, {
			'DJANGO_SUPERUSER_EMAIL': 'operator@example.com',
			'DJANGO_SUPERUSER_PASSWORD': 'TestPassword123!',
			'DJANGO_SUPERUSER_USERNAME': '',
		}):
			call_command('create_superuser', stdout=StringIO())
			call_command('create_superuser', stdout=StringIO())

		user_model = get_user_model()
		self.assertEqual(
			user_model.objects.filter(username='operator').count(),
			1,
		)

	def test_image_upload_uses_s3_key_parameter_and_configured_bucket(self):
		file_obj = SimpleUploadedFile('avatar.png', b'png-data', content_type='image/png')
		s3_client = Mock()

		with (
			override_settings(
				NEON_STORAGE_ENDPOINT='https://storage.example.com/',
				NEON_STORAGE_ACCESS_KEY_ID='access-key',
				NEON_STORAGE_SECRET_ACCESS_KEY='secret-key',
				NEON_STORAGE_REGION='us-east-1',
				NEON_STORAGE_BUCKET='campusbite',
			),
			patch('api.storage.get_neon_s3_client', return_value=s3_client),
		):
			url = upload_image_to_neon(file_obj, folder='avatars')

		upload_arguments = s3_client.put_object.call_args.kwargs
		self.assertEqual(url.split('/')[2], 'storage.example.com')
		self.assertEqual(upload_arguments['Bucket'], 'campusbite')
		self.assertIn('Key', upload_arguments)
		self.assertNotIn('key', upload_arguments)


@override_settings(
	EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
	CELERY_TASK_ALWAYS_EAGER=True,
	CELERY_TASK_EAGER_PROPAGATES=True,
)
class EmailOTPFlowTests(APITestCase):
	def test_google_signup_sends_welcome_email(self):
		user = get_user_model().objects.create_user(
			username='google_student',
			email='google@example.com',
			password='TestPassword123!',
		)
		SocialAccount.objects.create(
			user=user,
			provider='google',
			uid='google-student-123',
			extra_data={'picture': 'https://example.com/google-avatar.png'},
		)

		with self.captureOnCommitCallbacks(execute=True):
			user_signed_up.send(sender=user.__class__, request=None, user=user)

		self.assertEqual(len(mail.outbox), 1)
		welcome_email = mail.outbox[0]
		self.assertIn('Welcome to Campus Bite', welcome_email.subject)
		self.assertIn('Set your weekly budget', welcome_email.body)
		profile = UserProfile.objects.get(user=user)
		self.assertEqual(profile.avatar_url, 'https://example.com/google-avatar.png')

	def test_google_social_account_update_sets_avatar_only_when_empty(self):
		user = get_user_model().objects.create_user(
			username='google_update_student',
			email='google-update@example.com',
			password='TestPassword123!',
		)
		account = SimpleNamespace(
			provider='google',
			extra_data={'picture': 'https://example.com/google-avatar.png'},
		)
		login = SimpleNamespace(user=user, account=account)

		social_account_updated.send(
			sender=SocialAccount,
			request=None,
			sociallogin=login,
		)
		profile = UserProfile.objects.get(user=user)
		self.assertEqual(profile.avatar_url, 'https://example.com/google-avatar.png')

		profile.avatar_url = 'https://example.com/custom-avatar.png'
		profile.save(update_fields=['avatar_url'])
		account.extra_data['picture'] = 'https://example.com/changed-google-avatar.png'
		social_account_updated.send(
			sender=SocialAccount,
			request=None,
			sociallogin=login,
		)
		profile.refresh_from_db()
		self.assertEqual(profile.avatar_url, 'https://example.com/custom-avatar.png')

	def test_registration_requires_otp_and_verification_enables_login(self):
		email = 'otpstudent@example.com'
		password = 'TestPassword123!'
		with self.captureOnCommitCallbacks(execute=True):
			registration_response = self.client.post(
				'/api/v1/auth/registration/',
				{
					'username': 'otp_student',
					'email': email,
					'password1': password,
					'password2': password,
				},
				format='json',
			)

		self.assertEqual(registration_response.status_code, 201)
		user = get_user_model().objects.get(email=email)
		email_address = EmailAddress.objects.get(user=user, email=email)
		self.assertFalse(email_address.verified)
		self.assertEqual(len(mail.outbox), 1)

		login_response = self.client.post(
			'/api/v1/auth/login/',
			{'email': email, 'password': password},
			format='json',
		)
		self.assertNotEqual(login_response.status_code, 200)

		otp = EmailOTP.objects.get(user=user)
		self.assertIn(otp.code, mail.outbox[0].body)
		self.assertEqual(len(mail.outbox[0].alternatives), 1)
		html_body, content_type = mail.outbox[0].alternatives[0]
		self.assertEqual(content_type, 'text/html')
		self.assertIn(otp.code, html_body)
		self.assertIn('Confirm your email address', html_body)
		self.assertIn(f'{settings.FRONTEND_URL}/campus-bite-logo.jpeg', html_body)
		with self.captureOnCommitCallbacks(execute=True):
			verify_response = self.client.post(
				'/api/v1/auth/email/verify/',
				{'email': email, 'code': otp.code},
				format='json',
			)
		self.assertEqual(verify_response.status_code, 200)
		self.assertIn('access-token', verify_response.cookies)
		self.assertIn('refresh-token', verify_response.cookies)
		self.assertTrue(EmailAddress.objects.get(pk=email_address.pk).verified)
		self.assertFalse(EmailOTP.objects.filter(user=user).exists())
		self.assertEqual(len(mail.outbox), 2)
		welcome_email = mail.outbox[1]
		self.assertIn('Welcome to Campus Bite', welcome_email.subject)
		self.assertIn('Set your weekly budget', welcome_email.body)
		self.assertEqual(len(welcome_email.alternatives), 1)
		welcome_html, content_type = welcome_email.alternatives[0]
		self.assertEqual(content_type, 'text/html')
		self.assertIn('Your student meal plan is ready!', welcome_html)
		self.assertIn('Open Campus Bite', welcome_html)
		self.assertIn(f'{settings.FRONTEND_URL}/campus-bite-logo.jpeg', welcome_html)

		login_response = self.client.post(
			'/api/v1/auth/login/',
			{'email': email, 'password': password},
			format='json',
		)
		self.assertEqual(login_response.status_code, 200)

	def test_resend_obeys_cooldown_and_sends_a_rotated_code_when_eligible(self):
		user = get_user_model().objects.create_user(
			username='pending_student',
			email='pending@example.com',
			password='TestPassword123!',
		)
		EmailAddress.objects.create(
			user=user,
			email=user.email,
			primary=True,
			verified=False,
		)
		otp = EmailOTP.generate_for_user(user)

		with self.captureOnCommitCallbacks(execute=True):
			response = self.client.post(
				'/api/v1/auth/email/resend/',
				{'email': user.email},
				format='json',
			)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(len(mail.outbox), 0)

		otp.sent_at -= timedelta(seconds=61)
		otp.save(update_fields=['sent_at'])
		with self.captureOnCommitCallbacks(execute=True):
			response = self.client.post(
				'/api/v1/auth/email/resend/',
				{'email': user.email},
				format='json',
			)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(len(mail.outbox), 1)
		otp.refresh_from_db()
		self.assertIn(otp.code, mail.outbox[0].body)
