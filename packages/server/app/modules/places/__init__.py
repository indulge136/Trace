from fastapi import APIRouter

from . import directory, discovery, questions, signals
from .models import Answer, Correction, DirectoryAction, Question, QuestionNote
from .questions import question_dict

router = APIRouter()
router.include_router(directory.router)
router.include_router(discovery.router)
router.include_router(questions.router)
router.include_router(signals.router)

__all__ = ["router", "Answer", "Question", "QuestionNote", "Correction", "DirectoryAction", "question_dict"]
