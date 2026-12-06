from __future__ import annotations

from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import services
from ..models import OperatorRating, Review
from .serializers import ReviewCreateSerializer, ReviewSerializer


class ReviewListCreateView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReviewSerializer

    def get_queryset(self):
        return Review.objects.filter(customer=self.request.user).select_related("operator", "trip")

    def post(self, request):
        serializer = ReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        review = services.create_review(
            customer=request.user,
            booking=data["booking"],
            overall_rating=data["overall_rating"],
            punctuality_rating=data.get("punctuality_rating"),
            service_rating=data.get("service_rating"),
            vehicle_rating=data.get("vehicle_rating"),
            comment=data.get("comment", ""),
        )
        return Response(ReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class ReviewDetailView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReviewSerializer

    def get_queryset(self):
        return Review.objects.filter(customer=self.request.user).select_related("operator", "trip")


class OperatorReviewsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request, operator_id):
        reviews = Review.objects.filter(operator_id=operator_id, is_published=True).select_related(
            "customer"
        )
        rating = OperatorRating.objects.filter(operator_id=operator_id).first()
        summary = {
            "average": str(rating.average) if rating else "0.00",
            "count": rating.count if rating else 0,
        }
        return Response({"summary": summary, "results": ReviewSerializer(reviews, many=True).data})
