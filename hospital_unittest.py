from itertools import count
import unittest
from unittest.mock import Mock, patch

from hospital_emergency import (
    AgeRiskStrategy,
    CardiacEmergency,
    Department,
    Doctor,
    Emergency,
    EmergencyFactory,
    EmergencyObserver,
    EmergencyStatus,
    GeneralEmergency,
    HospitalSystem,
    Patient,
    SeverityStrategy,
    VitalSignsStrategy,
)


def make_patient(
    *,
    patient_id: str = "P1",
    name: str = "Ahmed",
    age: int = 40,
    heart_rate: int = 80,
    systolic_bp: int = 120,
    oxygen_saturation: int = 98,
    is_conscious: bool = True,
) -> Patient:
    return Patient(
        patient_id=patient_id,
        name=name,
        age=age,
        heart_rate=heart_rate,
        systolic_bp=systolic_bp,
        oxygen_saturation=oxygen_saturation,
        is_conscious=is_conscious,
    )


class TestEmergencyFactory(unittest.TestCase):
    def setUp(self) -> None:
        self.factory = EmergencyFactory()

    def test_creates_emergency_ignoring_case_and_whitespace(self) -> None:
        emergency = self.factory.create_emergency(
            "  CARDIAC  ", make_patient(), Department.EMERGENCY
        )
        self.assertIsInstance(emergency, CardiacEmergency)

    def test_unknown_kind_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.factory.create_emergency(
                "dental", make_patient(), Department.GENERAL_WARD
            )


class TestPriorityStrategies(unittest.TestCase):
    def test_severity_strategy_returns_base_severity(self) -> None:
        emergency = CardiacEmergency(make_patient(), Department.EMERGENCY)
        self.assertEqual(SeverityStrategy().calculate(emergency), 90)

    def test_vital_signs_strategy_scores_and_caps_at_100(self) -> None:
        strategy = VitalSignsStrategy()

        stable = CardiacEmergency(make_patient(), Department.EMERGENCY)
        self.assertEqual(strategy.calculate(stable), 45)  # 90 // 2

        critical = CardiacEmergency(
            make_patient(
                heart_rate=130,
                systolic_bp=85,
                oxygen_saturation=84,
                is_conscious=False,
            ),
            Department.EMERGENCY,
        )
        self.assertEqual(strategy.calculate(critical), 100)  # 135 capped at 100

    def test_age_risk_strategy_boundaries(self) -> None:
        strategy = AgeRiskStrategy()
        cases = [(4, 45), (5, 30), (64, 30), (65, 45)]
        for age, expected in cases:
            with self.subTest(age=age):
                emergency = GeneralEmergency(
                    make_patient(age=age), Department.GENERAL_WARD
                )
                self.assertEqual(strategy.calculate(emergency), expected)


class TestObserverNotifications(unittest.TestCase):
    def test_attach_deduplicates_and_detach_stops_updates(self) -> None:
        emergency = GeneralEmergency(make_patient(), Department.GENERAL_WARD)
        observer = Mock(spec=EmergencyObserver)

        emergency.attach(observer)
        emergency.attach(observer)  # duplicate should be ignored
        emergency.update_status(EmergencyStatus.ASSIGNED)
        observer.update.assert_called_once()

        observer.reset_mock()
        emergency.detach(observer)
        emergency.update_status(EmergencyStatus.IN_PROGRESS)
        observer.update.assert_not_called()

    def test_same_status_does_not_notify(self) -> None:
        emergency = GeneralEmergency(make_patient(), Department.GENERAL_WARD)
        observer = Mock(spec=EmergencyObserver)
        emergency.attach(observer)

        emergency.update_status(EmergencyStatus.REPORTED)
        observer.update.assert_not_called()


class TestHospitalSystem(unittest.TestCase):
    def setUp(self) -> None:
        Emergency._ids = count(1)
        self.system = HospitalSystem(SeverityStrategy())

    def test_queue_reorders_on_strategy_change_and_excludes_resolved(self) -> None:
        first = self.system.report_emergency(
            "cardiac",
            make_patient(patient_id="P1", name="Ahmed", age=58,
                         heart_rate=110, systolic_bp=105, oxygen_saturation=95),
            Department.EMERGENCY,
        )
        self.system.report_emergency(
            "respiratory",
            make_patient(patient_id="P2", name="Mona", age=72,
                         heart_rate=128, systolic_bp=85, oxygen_saturation=84),
            Department.ICU,
        )
        self.system.report_emergency(
            "general",
            make_patient(patient_id="P3", name="Yousef", age=30),
            Department.GENERAL_WARD,
        )

        self.assertEqual(
            [e.patient.name for e in self.system.get_priority_queue()],
            ["Ahmed", "Mona", "Yousef"],
        )

        self.system.set_strategy(VitalSignsStrategy())
        self.assertEqual(
            [e.patient.name for e in self.system.get_priority_queue()],
            ["Mona", "Ahmed", "Yousef"],  # scores: 97, 45, 15
        )

        self.system.change_status(first.emergency_id, EmergencyStatus.RESOLVED)
        self.assertEqual(
            [e.patient.name for e in self.system.get_priority_queue()],
            ["Mona", "Yousef"],
        )

    def test_late_registered_doctor_only_gets_active_department_emergencies(self) -> None:
        active = self.system.report_emergency(
            "cardiac", make_patient(patient_id="P1"), Department.EMERGENCY
        )
        resolved = self.system.report_emergency(
            "trauma", make_patient(patient_id="P2"), Department.EMERGENCY
        )
        other_dept = self.system.report_emergency(
            "general", make_patient(patient_id="P3"), Department.ICU
        )
        self.system.change_status(resolved.emergency_id, EmergencyStatus.RESOLVED)

        doctor = Doctor("D1", "Sara", Department.EMERGENCY)
        with patch.object(doctor, "update") as mock_update:
            self.system.register_doctor(doctor)
            self.system.change_status(active.emergency_id, EmergencyStatus.IN_PROGRESS)
            self.system.change_status(other_dept.emergency_id, EmergencyStatus.IN_PROGRESS)

            mock_update.assert_called_once()
            self.assertEqual(mock_update.call_args[0][0], active)

    def test_change_status_unknown_id_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.system.change_status("E999", EmergencyStatus.ASSIGNED)


if __name__ == "__main__":
    unittest.main()