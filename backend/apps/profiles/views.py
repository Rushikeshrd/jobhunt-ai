from rest_framework.response import Response
from rest_framework.views import APIView

from apps.matching.services import try_refresh_matches

from .serializers import serialize_profile, update_profile


class ProfileView(APIView):
    def get(self, request):
        return Response(serialize_profile(request.user))

    def patch(self, request):
        update_profile(request.user, request.data)
        try_refresh_matches(request.user)
        return Response(serialize_profile(request.user))
