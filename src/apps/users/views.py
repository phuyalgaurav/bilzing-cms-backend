from rest_framework.generics import CreateAPIView
from .serializers import UserModelSerializer
from .models import CustomUser
from rest_framework.permissions import AllowAny

class UserCreateView(CreateAPIView):
    queryset = CustomUser.objects.all()
    serializer_class = UserModelSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        user = CustomUser.objects.create_user(**serializer.validated_data)
        return user

