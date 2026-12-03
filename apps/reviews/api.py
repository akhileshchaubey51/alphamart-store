from decimal import Decimal
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.orders.models import Order, OrderItem
from apps.products.models import Product
from apps.reviews.models import ProductQuestion, Review, ReviewHelpfulVote


def _recalculate_product_rating(product: Product):
    agg = product.reviews.filter(is_approved=True).aggregate(avg=Avg("rating"), cnt=Count("id"))
    product.average_rating = round(Decimal(str(agg["avg"] or 4.5)), 2)
    product.review_count = agg["cnt"] or 0
    product.save(update_fields=["average_rating", "review_count"])


@api_view(["GET", "POST"])
@permission_classes([permissions.AllowAny])
def api_product_reviews(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)

    if request.method == "GET":
        reviews = [
            {
                "id": r.id,
                "author": r.user.get_full_name() or r.user.username,
                "rating": r.rating,
                "title": r.title,
                "comment": r.comment,
                "is_verified_purchase": r.is_verified_purchase,
                "helpful_count": r.helpful_count,
                "created_at": r.created_at.strftime("%d %b %Y"),
            }
            for r in product.reviews.filter(is_approved=True).select_related("user")
        ]
        questions = [
            {
                "id": q.id,
                "author": q.user.username,
                "question": q.question,
                "created_at": q.created_at.strftime("%d %b %Y"),
                "answers": [
                    {"author": a.user.username, "answer": a.answer, "is_official": a.is_official}
                    for a in q.answers.select_related("user")
                ],
            }
            for q in product.questions.prefetch_related("answers__user").select_related("user")[:15]
        ]
        return Response({
            "average_rating": str(product.average_rating),
            "review_count": product.review_count,
            "reviews": reviews,
            "questions": questions,
        })

    if not request.user.is_authenticated:
        return Response({"detail": "Please log in to write a review."}, status=status.HTTP_401_UNAUTHORIZED)

    has_purchased = OrderItem.objects.filter(
        order__user=request.user, product=product
    ).exclude(order__status=Order.STATUS_CANCELLED).exists()
    if not has_purchased:
        return Response(
            {"detail": "Only customers who have purchased this product can submit a verified-purchase review."},
            status=status.HTTP_403_FORBIDDEN,
        )

    try:
        rating = int(request.data.get("rating", 5))
    except (TypeError, ValueError):
        return Response({"detail": "Rating must be between 1 and 5."}, status=status.HTTP_400_BAD_REQUEST)
    if rating < 1 or rating > 5:
        return Response({"detail": "Rating must be between 1 and 5."}, status=status.HTTP_400_BAD_REQUEST)

    title = (request.data.get("title") or "").strip()
    comment = (request.data.get("comment") or "").strip()
    if not title or not comment:
        return Response({"detail": "Review title and comment are required."}, status=status.HTTP_400_BAD_REQUEST)

    review, _ = Review.objects.update_or_create(
        product=product,
        user=request.user,
        defaults={
            "rating": rating,
            "title": title,
            "comment": comment,
            "is_verified_purchase": True,
            "is_approved": True,
        },
    )
    _recalculate_product_rating(product)
    return Response({"id": review.id, "message": "Verified review published."}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_review_helpful(request, review_id):
    review = get_object_or_404(Review, pk=review_id)
    vote, created = ReviewHelpfulVote.objects.get_or_create(review=review, user=request.user)
    if created:
        review.helpful_count += 1
        review.save(update_fields=["helpful_count"])
    return Response({"helpful_count": review.helpful_count, "voted": created})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_product_question(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    text = (request.data.get("question") or "").strip()
    if not text:
        return Response({"detail": "Question cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
    q = ProductQuestion.objects.create(product=product, user=request.user, question=text)
    return Response({"id": q.id, "question": q.question}, status=status.HTTP_201_CREATED)
