from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.assistant.models import AIConversation, AIMessage
from apps.assistant.services import handle_assistant_query


def _get_or_create_conversation(request):
    if not request.session.session_key:
        request.session.create()
    if request.user.is_authenticated:
        conv = AIConversation.objects.filter(user=request.user).order_by("-updated_at").first()
        if not conv:
            conv = AIConversation.objects.create(user=request.user)
        return conv
    conv = AIConversation.objects.filter(session_key=request.session.session_key, user__isnull=True).order_by("-updated_at").first()
    if not conv:
        conv = AIConversation.objects.create(session_key=request.session.session_key)
    return conv


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def api_assistant_chat(request):
    message = (request.data.get("message") or "").strip()
    if not message:
        return Response({"detail": "Please enter a question."}, status=status.HTTP_400_BAD_REQUEST)

    conv = _get_or_create_conversation(request)
    AIMessage.objects.create(conversation=conv, role="user", content=message)

    result = handle_assistant_query(message=message, user=request.user)
    assistant_msg = AIMessage.objects.create(
        conversation=conv,
        role="assistant",
        content=result["reply"],
        recommended_products=result["products"],
        provider_used=result["provider_used"],
    )
    return Response({
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "reply": result["reply"],
        "products": result["products"],
        "provider_used": result["provider_used"],
    })


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def api_assistant_history(request):
    conv = _get_or_create_conversation(request)
    msgs = [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "products": m.recommended_products,
            "provider_used": m.provider_used,
            "created_at": m.created_at.isoformat(),
        }
        for m in conv.messages.all()[:40]
    ]
    return Response({"conversation_id": conv.id, "messages": msgs})
