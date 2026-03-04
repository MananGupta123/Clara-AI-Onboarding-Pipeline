# Changelog: v1 → v2

**Account**: `ben-s-electric-solutions`  
**Updated**: 2026-03-04T18:13:17+00:00  

## Changes (11)

### `company_name`

✅ **Confirmed** (no change)

**Value:**
```
Ben's Electric Solutions
```

*Reason: confirmed during onboarding call*

---

### `contact_name`

✏️ **Modified**

**Before (v1):**
```
Ben Penoyer
```

**After (v2):**
```
Ben
```

*Reason: confirmed during onboarding call*

---

### `contact_email`

✏️ **Modified**

**Before (v1):**
```
Ben@Benselectricsolutionsteam.com
```

**After (v2):**
```
info@benselectricsolutionsteam.com
```

*Reason: confirmed during onboarding call*

---

### `business_hours.days`

✅ **Confirmed** (no change)

**Value:**
```
  - Monday
  - Tuesday
  - Wednesday
  - Thursday
  - Friday
```

*Reason: confirmed during onboarding call*

---

### `business_hours.start`

✅ **Confirmed** (no change)

**Value:**
```
08:00
```

*Reason: confirmed during onboarding call*

---

### `business_hours.end`

➕ **Added**

**Before (v1):**
```
*not set*
```

**After (v2):**
```
16:35
```

*Reason: confirmed during onboarding call*

---

### `non_emergency_routing_rules.action`

✅ **Confirmed** (no change)

**Value:**
```
Collect caller name, phone, and reason for call, then dispatch for next business day callback
```

*Reason: confirmed during onboarding call*

---

### `after_hours_flow_summary`

➕ **Added**

**Before (v1):**
```
*not set*
```

**After (v2):**
```
No emergency calls, except for existing builders and one property manager (GNM Pressure Washing) who...
```

*Reason: confirmed during onboarding call*

---

### `office_hours_flow_summary`

➕ **Added**

**Before (v1):**
```
*not set*
```

**After (v2):**
```
Clara will answer calls, and if needed, transfer to Ben's second number
```

*Reason: confirmed during onboarding call*

---

### `questions_or_unknowns`

✏️ **Modified**

**Before (v1):**
```
  - business hours end time
  - timezone
  - fallback contact for emergency
  - escalation order for emergency
```

**After (v2):**
```
  - Second number details
  - GNM Pressure Washing contact details
```

*Reason: confirmed during onboarding call*

---

### `notes`

✏️ **Modified**

**Before (v1):**
```
Estimated call volume is around 20-50 calls per week. Interested in trying for three months. Starter...
```

**After (v2):**
```
Ben has a second number for personal use, and Clara can transfer calls to it. Ben wants to test Clar...
```

*Reason: confirmed during onboarding call*

---

## Unchanged Fields (15)

The following fields were not modified during onboarding:

- `business_hours.timezone`
- `call_transfer_rules.fallback_action`
- `call_transfer_rules.fallback_message`
- `call_transfer_rules.retries`
- `call_transfer_rules.timeout_seconds`
- `contact_phone`
- `emergency_definition`
- `emergency_routing_rules.escalation_order`
- `emergency_routing_rules.fallback_contact`
- `emergency_routing_rules.primary_contact.name`
- `emergency_routing_rules.primary_contact.phone`
- `integration_constraints`
- `non_emergency_routing_rules.details`
- `office_address`
- `services_supported`

## ❓ Questions Still Open (2)

These items still need clarification:

- Second number details
- GNM Pressure Washing contact details
