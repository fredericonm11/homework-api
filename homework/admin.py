from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Assignment, Student, Submission, Teacher, User

admin.site.register(User, UserAdmin)
admin.site.register(Student)
admin.site.register(Teacher)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ["name", "created_by", "due_date", "created_at"]
    search_fields = ["name"]


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ["assignment", "student", "submitted_at", "grade", "graded_at"]
    list_filter = ["grade", "assignment"]
