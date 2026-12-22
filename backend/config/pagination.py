from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


def paginate_response(queryset, request, serializer_class, view=None):
    """Apply standard DRF page-number pagination to an APIView queryset."""
    if hasattr(queryset, "ordered") and not queryset.ordered:
        queryset = queryset.order_by("id")

    paginator = StandardResultsSetPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    serializer = serializer_class(page, many=True)
    return paginator.get_paginated_response(serializer.data)
