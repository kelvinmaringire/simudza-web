from django.urls import path

from .views import (
    DirectoryIndexView,
    DirectoryProductDetailView,
    DirectoryResultsView,
    ProductRequestView,
)

app_name = "directory"

urlpatterns = [
    path("", DirectoryIndexView.as_view(), name="index"),
    path("results/", DirectoryResultsView.as_view(), name="results"),
    # Must stay above <slug:slug>/, or this reads as a product slug and 404s.
    path("request/", ProductRequestView.as_view(), name="request"),
    path("<slug:slug>/", DirectoryProductDetailView.as_view(), name="product"),
]
