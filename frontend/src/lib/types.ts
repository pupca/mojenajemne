export type MemberRole = 'owner' | 'manager'
export type LeaseRef = { id: string; label: string }
export type BankTransaction = {
  id: string
  source: 'email' | 'upload'
  bank: string
  bank_label: string
  /** The bank's DKIM signature checked out. */
  verified: boolean
  direction: 'in' | 'out'
  amount: number
  currency: string
  booked_on: string
  own_account: string
  counter_account: string
  counter_name: string
  variable_symbol: string
  bank_reference: string
  status: 'proposed' | 'review' | 'matched' | 'ignored'
  status_label: string
  suggested_lease: LeaseRef | null
  reason: string
  /** Credited by the matching rules without the manager (#77); `reason` says which rule. */
  auto: boolean
  /** Matched as the lease's deposit received (#42), not as rent. */
  as_deposit: boolean
  lease: LeaseRef | null
  received_at: string
  decided_at: string | null
}
export type Organization = { id: string; name: string; role: MemberRole }
export type Member = {
  id: string
  name: string
  email: string
  role: MemberRole
  role_label: string
  /** 'active' once they have logged in. */
  status: 'active' | 'invited'
  invited_at: string | null
  is_me: boolean
}
export type Me = {
  id: string
  email: string
  name: string
  /** Administrace (#96): the platform operator's section at /admin. */
  is_superuser: boolean
  /** Přihlásit se jako (#88): the superadmin who switched into this session. */
  impersonated_by: string | null
  /** The user is the contact person of a lease and uses the tenant portal. */
  portal: boolean
  organizations: Organization[]
}

type PortalStatus = 'none' | 'invited' | 'active'

export type ChargeRuleKind = 'rent' | 'advance' | 'extra_rent'

export type ChargeRule = {
  id: string
  item_key: string
  kind: ChargeRuleKind
  label: string
  property: string | null
  amount: number
  valid_from: string
  valid_to: string | null
  amendment: string | null
}

export type PropertyKind = 'flat' | 'house' | 'garage' | 'parking' | 'commercial' | 'other'

export type LeaseStatus = 'draft' | 'active' | 'ended'

export type TenantRef = { id: string; name: string }

/** A lease as listed under a property or a tenant. */
export type LeaseSummary = {
  id: string
  property: string
  property_name: string
  address: string
  /** The tenant the app talks to; tenant_names adds the co-tenants. */
  tenant: TenantRef
  tenant_names: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  current?: boolean
}

export type Occupancy = 'occupied' | 'vacant' | 'inactive'

/** The rented thing itself: a flat, garage or parking space at an address. */
export type Property = {
  id: string
  name: string
  address: string
  kind: PropertyKind
  status: 'active' | 'inactive'
  occupancy: Occupancy
  current_lease: LeaseSummary | null
  /** The nearest started lease beginning after today (#46). */
  upcoming_lease: LeaseSummary | null
  /** Decimal as a string, e.g. "54.0". */
  area: string | null
  layout: string
  floor: number | null
  asking_rent: number | null
  asking_services: number | null
  available_from: string | null
  description: string
  photo_count: number
  cover_photo: string | null
}

export type PropertyPhoto = {
  id: string
  url: string
  width: number
  height: number
  position: number
}

export type PropertyDetail = Property & {
  leases: LeaseSummary[]
  photos: PropertyPhoto[]
}

export type Listing = { title: string; text: string; photo_count: number }

export type IdKind = '' | 'birth_number' | 'passport'

export type Tenant = {
  id: string
  name: string
  email: string
  phone: string
  /** Details for the lease contract. The first three only in the tenant's detail, not in lists. */
  birth_date?: string | null
  id_kind?: IdKind
  id_number?: string
  permanent_address: string
  delivery_address: string
  vat_payer: boolean
  /** The account the tenant pays from (#77), normalized; payments without a VS match by it. */
  payment_account: string
  note: string
  leases: LeaseSummary[]
  outstanding: number
  overdue: number
  portal_status: PortalStatus
  portal_invited_at: string | null
  /** Optional e-mails (#44); the tenant switches them off in the portal. */
  notify_payment_received?: boolean
}

/** A co-tenant of a lease: no account, no portal, only written into the contract. */
export type CoTenant = {
  id: string
  name: string
  email: string
  phone: string
  birth_date: string | null
  id_kind: IdKind
  id_number: string
  permanent_address: string
  delivery_address: string
  vat_payer: boolean
}

export type AmendmentChange = {
  id?: string
  kind: 'set_amount' | 'add_item'
  item_key?: string
  charge_kind?: ChargeRuleKind | ''
  label?: string
  property?: string | null
  amount: number
  valid_to?: string | null
}

export type Amendment = {
  id: string
  label: string
  signed_on: string | null
  effective_from: string
  status: 'draft' | 'confirmed'
  confirmed_at: string | null
  changes: AmendmentChange[]
}

export type AmendmentPreview = {
  effective_from: string
  changes: {
    item_key: string
    label: string
    old_amount: number | null
    new_amount: number
    valid_from: string
    valid_to: string | null
  }[]
  monthly_total_before: number
  monthly_total_after: number
  affected_issued_charges: {
    id: string
    label: string
    period: string
    amount: number
  }[]
  warnings: string[]
}

export type Lease = {
  id: string
  property: string
  property_name: string
  address: string
  /** The one tenant the app talks to (e-mails, signatures, portal). */
  tenant: string
  tenant_detail: {
    id: string
    name: string
    email: string
    phone: string
    portal_status: PortalStatus
    portal_invited_at: string | null
  }
  /** Other people renting with the tenant: details of this lease only (#78). */
  co_tenants: CoTenant[]
  tenant_names: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  due_day: number
  variable_symbol: string
  bank_account: string
  payment_reference: string
  charge_rules: ChargeRule[]
  /** Why the start cannot change or the lease cannot be deleted ("" = allowed); null in lists. */
  locks: { start: string; delete: string } | null
}

export type MonthStatus = 'paid' | 'partially_paid' | 'partially_paid_overdue' | 'overdue' | 'due'

type HistoryRow = {
  period: string
  due_date: string
  charged: number
  paid: number
  remaining: number
  status: MonthStatus
  items: { id: string; kind: string; label: string; amount: number }[]
}

type Payment = {
  id: string
  received_on: string
  amount: number
  variable_symbol: string
  note: string
  cancelled_at: string | null
  cancel_reason: string
}

/** Jistota (#42): one per lease, outside the balance. `received_on` starts interest later (#84). */
export type Deposit = {
  id: string
  amount: number
  due_date: string | null
  received_on: string | null
  returned_on: string | null
  returned_amount: number | null
  return_note: string
  note: string
  status: 'pending' | 'received' | 'returned'
  /** Received with a bank notice: undone in Platby a banka, not by editing the date. */
  from_bank: boolean
}

export type Balance = {
  charged: number
  paid: number
  balance: number
  outstanding: number
  credit: number
  overdue: number
  next_due: { date: string; amount: number } | null
  history: HistoryRow[]
  payments: Payment[]
  deposits: Deposit[]
  qr_payment: string | null
}

type OverviewItemKind =
  | 'overdue'
  | 'sign_me'
  | 'no_charges'
  | 'deposit'
  | 'due'
  | 'unsigned'
  | 'awaiting_tenant'
  | 'ending'
  | 'starting'
  | 'amendment'
  | 'vacant'
  | 'reminder'

/** One thing to handle on the home screen, computed by the server. */
export type OverviewItem = {
  kind: OverviewItemKind
  property: string
  property_name: string
  address: string
  lease: string | null
  tenant: TenantRef | null
  amount: number | null
  date: string | null
  days: number | null
  label: string
  photo_count?: number
  /** Document items (sign_me, awaiting_tenant, unsigned): the document and its title in `label`. */
  document?: string
  pdf?: boolean
  declined?: boolean
}

export type Overview = {
  month: string
  /** Issued charges due in the month; drafts have none. */
  expected: number
  /** `expected` by the month the charges are for (null: one-off charges). */
  expected_by_period: { period: string | null; amount: number }[]
  /** What active leases should have issued for the month by today but have not. */
  missing: number
  missing_leases: number
  received: number
  overdue: number
  overdue_leases: number
  active_leases: number
  properties: number
  occupied: number
  vacant: number
  worklist: OverviewItem[]
  recent_payments: {
    id: string
    received_on: string
    amount: number
    lease: string
    property_name: string
    tenant_names: string
  }[]
}

export type DocumentKind = 'contract' | 'amendment' | 'handover' | 'settlement' | 'other'

export type LeaseDocument = {
  id: string
  kind: DocumentKind
  kind_label: string
  title: string
  amendment: string | null
  amendment_label: string
  original_name: string
  content_type: string
  size: number
  published: boolean
  created_at: string
  url: string
  signature: Signature | null
  signature_history: SignatureHistoryItem[]
  locked: boolean
  uploaded_by_name: string
}

type SignatureHistoryItem = {
  id: string
  method: Signature['method']
  status: Signature['status']
  status_label: string
  created_at: string
  cancelled_at: string | null
  decline_reason: string
}

type SignatureSigner = {
  id: string
  role: 'tenant' | 'co_tenant' | 'landlord'
  name: string
  email: string
  status: 'pending' | 'signed' | 'declined'
  notified_at: string | null
  signed_at: string | null
  declined_at: string | null
  decline_reason: string
  verified_by: string
  ip_address: string | null
  user_agent: string
}

export type Signature = {
  id: string
  method: 'in_app' | 'external'
  status: 'pending' | 'completed' | 'declined' | 'cancelled'
  status_label: string
  created_at: string
  created_by: string
  completed_at: string | null
  signed_on: string | null
  note: string
  document_sha256: string
  signed_sha256: string
  /** The signed PDF exists; the document's url then serves only it. */
  signed: boolean
  signers: SignatureSigner[]
}

export type PortalLeaseSummary = {
  id: string
  property_name: string
  address: string
  organization: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  status_label: string
}

/** Váš pronajímatel (#101): the profile and the contacts shown to tenants. */
export type PortalLandlord = {
  kind: 'person' | 'company'
  name: string
  ico: string
  dic: string
  address: string
  email: string
  phone: string
  contacts: { name: string; role: string; phone: string; email: string }[]
}
export type PortalLease = PortalLeaseSummary & {
  tenant_name: string
  landlord: PortalLandlord
  due_day: number
  bank_account: string
  variable_symbol: string
  monthly: { label: string; kind: string; amount: number }[]
  outstanding: number
  overdue: number
  credit: number
  next_due: { date: string; amount: number } | null
  qr_payment: string | null
  /** What the QR pays: the debt, or with nothing owed the monthly payment (#66). */
  qr_for: 'outstanding' | 'monthly' | null
  qr_amount: number | null
  /** The deposit (#42), paid separately; `qr_payment` only while it is unpaid. */
  deposit: {
    amount: number
    due_date: string | null
    status: 'pending' | 'received' | 'returned'
    received_on: string | null
    returned_on: string | null
    returned_amount: number | null
    qr_payment: string | null
  } | null
  documents_to_sign: number
}

/** A page of a portal list, newest first, ten per page (#69). */
export type PortalPage<T> = {
  results: T[]
  count: number
  page: number
  pages: number
}

/** A month of the portal history (#103): its charges and the payments received in it. */
export type PortalHistoryRow = Omit<HistoryRow, 'status' | 'due_date'> & {
  /** Null for a month with payments only. */
  status: MonthStatus | null
  due_date: string | null
  /** The payments that paid this month, oldest charges first; `amount` is the part used here. */
  payments: (PortalPayment & { total: number })[]
}

export type PortalPayment = { id: string; received_on: string; amount: number }

export type PortalDocuments = PortalPage<PortalDocument> & {
  /** Every document waiting for the tenant's signature, whichever page is shown. */
  to_sign: PortalDocument[]
}

export type PortalDocument = {
  id: string
  title: string
  kind_label: string
  created_at: string
  size: number
  content_type: string
  url: string
  signature: {
    method: Signature['method']
    status: Signature['status']
    status_label: string
    completed_at: string | null
    signed_on: string | null
    my_status: SignatureSigner['status'] | null
    /** Who signs next in this portal account: the tenant, then each co-tenant (#80). */
    next_signer: { id: string; name: string; role: 'tenant' | 'co_tenant' } | null
    signers: {
      name: string
      role: SignatureSigner['role']
      status: SignatureSigner['status']
      signed_at: string | null
    }[]
  } | null
}

/** GET …/leases/<id>/start/: the charges that starting the lease issues right away. */
export type StartPreview = {
  months: {
    period: string
    due_date: string
    amount: number
    /** Before the current month: issued unless the manager leaves the past months out. */
    past: boolean
    items: { label: string; amount: number }[]
  }[]
}

/* Notifications (#44) ---------------------------------------------------------------------- */

export type OrganizationNotifySettings = {
  notify_tenant_payment_received: boolean
  reminders_enabled: boolean
  reminder_after_days: number
  reminder_repeat_days: number
}

export type MyNotifySettings = {
  notify_bank_review: boolean
  notify_bank_auto: boolean
  notify_tenant_signed: boolean
}

export type NotifySettings = {
  organization: OrganizationNotifySettings
  mine: MyNotifySettings
  can_edit_organization: boolean
}

export type SentEmail = {
  id: string
  kind: string
  kind_label: string
  recipients: string
  subject: string
  status: 'sent' | 'failed'
  status_label: string
  error: string
  lease: LeaseRef | null
  created_at: string
}

export type ReminderStatus = 'proposed' | 'sending' | 'sent' | 'failed' | 'dismissed' | 'paid'

export type Reminder = {
  id: string
  status: ReminderStatus
  status_label: string
  overdue: number
  oldest_due: string
  proposed_on: string
  sent_at: string | null
  decided_at: string | null
  note: string
  lease: LeaseRef
  tenant_email: string
}

export type PortalNotifySettings = {
  email: string
  items: { kind: string; label: string; enabled: boolean }[]
}

/** One landlord on the Nastavení page (#102); switches are saved through `lease`. */
export type PortalSettingsLandlord = PortalNotifySettings & { lease: string; landlord: string; leases: string[] }

export type PortalAccountSettings = {
  email: string
  google: boolean
  has_password: boolean
  landlords: PortalSettingsLandlord[]
}

/* Platform administration (#96) ------------------------------------------------------------ */

export type AdminOrganization = {
  id: string
  name: string
  created_at: string
  owners: string[]
  members: number
  properties: number
  leases: number
  tenants: number
  last_login: string | null
  suspended_at: string | null
  suspended_reason: string
}

export type AdminOrganizationDetail = AdminOrganization & {
  inbound_address: string
  settings: OrganizationNotifySettings
}

export type AdminUser = {
  id: string
  email: string
  name: string
  is_superuser: boolean
  is_active: boolean
  is_me: boolean
  last_login: string | null
  date_joined: string
  password: boolean
  google: boolean
  organizations: { id: string; name: string; role: MemberRole }[]
  leases: { id: string; property: string; organization: string }[]
}

export type AdminEmail = {
  id: string
  created_at: string
  organization: { id: string; name: string } | null
  kind: string
  kind_label: string
  recipients: string
  subject: string
  status: 'sent' | 'failed'
  status_label: string
  error: string
}

export type AdminEmails = {
  failed_week: number
  kinds: { value: string; label: string }[]
  results: AdminEmail[]
}

export type AdminRejectedNotice = {
  id: string
  created_at: string
  last_seen_at: string
  source: 'inbox' | 'imap'
  source_label: string
  reason: string
  subject: string
  sender: string
  organization: { id: string; name: string } | null
  resolved_at: string | null
  transaction: { amount: number; status_label: string } | null
}

export type AdminBank = {
  organizations: {
    id: string
    name: string
    suspended: boolean
    last_notice: string | null
    stale: boolean
    review: number
    unverified: number
    rejected: number
  }[]
  unassigned: number
  rejected: AdminRejectedNotice[]
}

export type AdminTaskState = 'ok' | 'failing' | 'stale' | 'never'

export type AdminSystem = {
  version: string
  commit_url: string
  tasks: {
    key: string
    task: string
    label: string
    interval: number
    state: AdminTaskState
    last_started_at: string | null
    last_finished_at: string | null
    last_success_at: string | null
    last_result: string
    last_error_at: string | null
    last_error: string
    failures: number
  }[]
}

export type AuditEntry = {
  id: string
  created_at: string
  action: string
  action_label: string
  actor_email: string
  target_email: string
  organization_name: string
  detail: string
  ip: string | null
}

/** Landlord profile of an organization (#100). */
export type Landlord = {
  landlord_kind: 'person' | 'company'
  landlord_name: string
  /** landlord_name, or the organization's name when empty. */
  display_name: string
  ico: string
  dic: string
  address: string
  contact_email: string
  contact_phone: string
  can_edit: boolean
}
export type Contact = {
  id: string
  name: string
  role: string
  phone: string
  email: string
  /** Shown to tenants. */
  public: boolean
  position: number
}

/** Administrace → smlouvy organizace (#121). */
export type AdminLeaseRow = {
  id: string
  property_name: string
  tenant_names: string
  start_date: string
  end_date: string | null
  status: LeaseStatus
  variable_symbol: string
  charges: number
  outstanding: number
  credit: number
  overdue: number
}

export type AdminLease = Lease & {
  organization: { id: string; name: string }
  history: {
    charges: number
    charged: number
    payments: number
    paid: number
    bank_payments: number
    deposits: number
    documents: number
    amendments: number
    reminders: number
  }
  balance: { charged: number; paid: number; balance: number; overdue: number }
  properties: { id: string; name: string }[]
}

/** Administrace → nemovitosti organizace (#119). */
export type AdminPropertyRow = {
  id: string
  name: string
  address: string
  kind: PropertyKind
  status: 'active' | 'inactive'
  occupancy: Occupancy
  leases: number
  photos: number
}

export type AdminProperty = Omit<Property, 'photo_count'> & {
  organization: { id: string; name: string }
  leases: LeaseSummary[]
  photos: number
  photo_count: number
}

/** Vyúčtování of a lease (#130). */
export type SettlementResult = 'debt' | 'refund' | 'even'

export type Settlement = {
  id: string
  period: string
  result: SettlementResult
  amount: number
  charge: { id: string; label: string; due_date: string } | null
  document: { id: string; title: string; url: string }
  refunded_on: string | null
  note: string
  created_at: string
}
