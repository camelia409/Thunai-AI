"""SYNTHETIC demo identities (prototype only). Not real people."""

DEMO_USERS = {
    "patient_a": {"user_id": "usr_demo_pat01", "role": "patient", "patient_id": "pat_demo01"},
    "patient_b": {"user_id": "usr_demo_pat02", "role": "patient", "patient_id": "pat_demo02"},
    "caregiver_a": {"user_id": "usr_demo_cg01", "role": "caregiver", "patient_id": "pat_demo01"},
    "trusted_a": {"user_id": "usr_demo_tc01", "role": "trusted_contact", "patient_id": "pat_demo01"},
}
# Role assignments: (user_id) -> (role, patient_id). Tokens must match these.
ASSIGNMENTS = {u["user_id"]: (u["role"], u["patient_id"]) for u in DEMO_USERS.values()}
# Trusted contacts registered by patients: tct id -> (user_id, patient_id).
TRUSTED_CONTACTS = {"tct_demo0001": ("usr_demo_tc01", "pat_demo01")}
