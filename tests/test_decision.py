from src.healthtech_bot import AppointmentRequest, decide_notification


def test_unconfirmed_appointment_is_not_sent_to_a_patient():
    request = AppointmentRequest("apt-1", "Mina", "Dr. Lee", "Tuesday at 10:30", "sms", False)
    decision = decide_notification(request, "Do not include diagnosis in notifications.")
    assert decision.send is False
    assert decision.reason == "appointment is not confirmed"


def test_confirmed_appointment_uses_the_approved_channel():
    request = AppointmentRequest("apt-2", "Mina", "Dr. Lee", "Tuesday at 10:30", "sms", True)
    decision = decide_notification(request, "Do not include diagnosis in notifications.")
    assert decision.send is True
    assert "Mina" in decision.message

