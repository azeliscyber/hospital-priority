
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from itertools import count


class Department(Enum):
    EMERGENCY = "Emergency Department"
    ICU = "Intensive Care Unit"
    OPERATING_ROOM = "Operating Room"
    GENERAL_WARD = "General Ward"


class EmergencyStatus(Enum):
    REPORTED = "Reported"
    ASSIGNED = "Assigned"
    IN_PROGRESS = "In progress"
    RESOLVED = "Resolved"


@dataclass
class Patient:
    patient_id: str
    name: str
    age: int
    heart_rate: int
    systolic_bp: int
    oxygen_saturation: int
    is_conscious: bool = True


# ---------- Observer ----------
class EmergencyObserver(ABC):
    @abstractmethod
    def update(self, emergency: Emergency, message: str) -> None: ...


class EmergencySubject:
    def __init__(self) -> None:
        self._observers: list[EmergencyObserver] = []

    def attach(self, observer: EmergencyObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: EmergencyObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self, message: str) -> None:
        for observer in list(self._observers):
            observer.update(self, message)


class Doctor(EmergencyObserver):
    def __init__(self, doctor_id: str, name: str, department: Department) -> None:
        self.doctor_id = doctor_id
        self.name = name
        self.department = department

    def update(self, emergency: Emergency, message: str) -> None:
        print(f"  [To Dr. {self.name}] {emergency.emergency_id} "
              f"({emergency.patient.name}): {message}")


# ---------- Emergencies ----------
class Emergency(EmergencySubject, ABC):
    _ids = count(1)

    def __init__(self, patient: Patient, department: Department) -> None:
        super().__init__()
        self.emergency_id = f"E{next(self._ids):03d}"
        self.patient = patient
        self.department = department
        self.status = EmergencyStatus.REPORTED
        self.priority_score = 0

    @abstractmethod
    def base_severity(self) -> int:
        """Severity of this emergency type, 0-100."""

    def update_status(self, status: EmergencyStatus) -> None:
        if status == self.status:
            return
        old, self.status = self.status, status
        self.notify(f"status changed: {old.value} -> {status.value}")


class CardiacEmergency(Emergency):
    def base_severity(self) -> int:
        return 90


class TraumaEmergency(Emergency):
    def base_severity(self) -> int:
        return 80


class RespiratoryEmergency(Emergency):
    def base_severity(self) -> int:
        return 75


class GeneralEmergency(Emergency):
    def base_severity(self) -> int:
        return 30


# ---------- Factory ----------
class EmergencyFactory:
    _registry: dict[str, type[Emergency]] = {
        "cardiac": CardiacEmergency,
        "trauma": TraumaEmergency,
        "respiratory": RespiratoryEmergency,
        "general": GeneralEmergency,
    }

    def create_emergency(self, kind: str, patient: Patient,
                         department: Department) -> Emergency:
        try:
            emergency_class = self._registry[kind.strip().lower()]
        except KeyError:
            raise ValueError(f"Unknown emergency type: {kind!r}") from None
        return emergency_class(patient, department)


# ---------- Strategy (higher score = more urgent) ----------
class PriorityStrategy(ABC):
    @abstractmethod
    def calculate(self, emergency: Emergency) -> int: ...


class SeverityStrategy(PriorityStrategy):
    def calculate(self, emergency: Emergency) -> int:
        return emergency.base_severity()


class VitalSignsStrategy(PriorityStrategy):
    def calculate(self, emergency: Emergency) -> int:
        p = emergency.patient
        score = emergency.base_severity() // 2
        if not p.is_conscious:
            score += 30
        if p.oxygen_saturation < 90:
            score += 25
        if p.systolic_bp < 90:
            score += 20
        if p.heart_rate < 50 or p.heart_rate > 120:
            score += 15
        return min(score, 100)


class AgeRiskStrategy(PriorityStrategy):
    def calculate(self, emergency: Emergency) -> int:
        age = emergency.patient.age
        bonus = 15 if age < 5 or age >= 65 else 0
        return min(emergency.base_severity() + bonus, 100)


# ---------- Coordinator ----------
class HospitalSystem:
    def __init__(self, strategy: PriorityStrategy) -> None:
        self._factory = EmergencyFactory()
        self._strategy = strategy
        self._doctors: list[Doctor] = []
        self._emergencies: list[Emergency] = []

    def register_doctor(self, doctor: Doctor) -> None:
        self._doctors.append(doctor)
        for e in self._emergencies:
            if e.department == doctor.department and e.status != EmergencyStatus.RESOLVED:
                e.attach(doctor)

    def set_strategy(self, strategy: PriorityStrategy) -> None:
        self._strategy = strategy
        for e in self._emergencies:
            e.priority_score = strategy.calculate(e)

    def report_emergency(self, kind: str, patient: Patient,
                         department: Department) -> Emergency:
        emergency = self._factory.create_emergency(kind, patient, department)
        emergency.priority_score = self._strategy.calculate(emergency)
        for doctor in self._doctors:
            if doctor.department == department:
                emergency.attach(doctor)
        self._emergencies.append(emergency)
        emergency.notify(f"new {kind} emergency, priority {emergency.priority_score}")
        return emergency

    def change_status(self, emergency_id: str, status: EmergencyStatus) -> None:
        for e in self._emergencies:
            if e.emergency_id == emergency_id:
                e.update_status(status)
                return
        raise ValueError(f"Unknown emergency ID: {emergency_id}")

    def get_priority_queue(self) -> list[Emergency]:
        active = [e for e in self._emergencies if e.status != EmergencyStatus.RESOLVED]
        # sorted() is stable, so ties stay in order of arrival
        return sorted(active, key=lambda e: e.priority_score, reverse=True)


# ---------- Demo ----------
def print_queue(system: HospitalSystem, title: str) -> None:
    print(f"\n{title}")
    for e in system.get_priority_queue():
        print(f"  {e.emergency_id}  score={e.priority_score:3d}  "
              f"{type(e).__name__:22s} {e.patient.name} ({e.department.value})")


def main() -> None:
    system = HospitalSystem(SeverityStrategy())
    for i, (name, dept) in enumerate(zip(
            ["Sara", "Omar", "Lina", "Khalid"], Department), start=1):
        system.register_doctor(Doctor(f"D{i}", name, dept))

    print("Reporting emergencies")
    first = system.report_emergency(
        "cardiac", Patient("P1", "Ahmed", 58, 110, 105, 95), Department.EMERGENCY)
    system.report_emergency(
        "respiratory", Patient("P2", "Mona", 72, 128, 85, 84), Department.ICU)
    system.report_emergency(
        "general", Patient("P3", "Yousef", 30, 80, 120, 98), Department.GENERAL_WARD)

    print_queue(system, "Queue by type severity")
    system.set_strategy(VitalSignsStrategy())
    print_queue(system, "Queue by vital signs")

    print("\nStatus updates")
    system.change_status(first.emergency_id, EmergencyStatus.IN_PROGRESS)
    system.change_status(first.emergency_id, EmergencyStatus.RESOLVED)
    print_queue(system, "Active queue")


if __name__ == "__main__":
    main()
