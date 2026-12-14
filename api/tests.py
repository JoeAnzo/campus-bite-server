from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase


class EmailLoginTests(APITestCase):
	def test_login_accepts_email_when_username_is_different(self):
		user_model = get_user_model()
		email = 'student@example.com'
		user_model.objects.create_user(
			username='campusbite_student',
			email=email,
			password='TestPassword123!',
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
