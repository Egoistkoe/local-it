from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class LoginBody(BaseModel):
    username: str
    password: str


class PasswordBody(BaseModel):
    old_password: str
    new_password: str


class AssetBody(BaseModel):
    asset_tag: str
    serial_number: str = ""
    name: str = ""
    category: str = "笔记本"
    brand: str = ""
    model: str = ""
    status: str = "在库"
    employee_name: str = ""
    department: str = ""
    location: str = ""
    purchase_date: Optional[str] = None
    purchase_cost: Optional[float] = None
    warranty_months: Optional[int] = None
    specs: str = ""
    notes: str = ""
    custom_fields: Dict[str, Any] = {}


class CheckoutBody(BaseModel):
    employee_name: str
    department: str = ""
    note: str = ""


class CheckinBody(BaseModel):
    location: str = ""
    status: str = "在库"
    note: str = ""


class EmployeeBody(BaseModel):
    employee_no: Optional[str] = None
    name: str
    department: str = ""
    email: str = ""
    phone: str = ""
    status: str = "在职"


class AiConfigBody(BaseModel):
    llm_base_url: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_model: Optional[str] = None
    system_prompt: Optional[str] = None
    require_confirm_for_writes: Optional[bool] = None


class ChatBody(BaseModel):
    message: str
    history: List[Dict[str, str]] = []


class ConfirmBody(BaseModel):
    action_id: str
    approve: bool


class ReportBody(BaseModel):
    report_type: str
    year: Optional[int] = None
    month: Optional[int] = None


class GmpAssetBody(BaseModel):
    hostname: str = ""
    ip_address: str = ""
    asset_tag: str
    serial_number: str = ""
    model: str = ""
    location: str = ""
    building: str = ""
    room: str = ""
    department: str = ""
    system_owner: str = ""
    system_owner_name: str = ""
    is_vendor_pc: str = "否"
    is_gmp: str = "是"
    instrument_name: str = ""
    instrument_software: str = ""
    instrument_code: str = ""
    instrument_asset_tag: str = ""
    onsite_person: str = ""
    notes: str = ""
    security_exception: str = ""
    hide_recycle_bin: str = "否"
    mac_address: str = ""
    os_name: str = ""
    os_version: str = ""
    sep_version: str = ""
    has_usb_permission: str = "否"
    no_local_admin: str = "是"
    anti_delete_enabled: str = "是"
    sccm_status: str = ""
    custom_fields: Dict[str, Any] = {}


class CustomFieldBody(BaseModel):
    scope: str = "asset"
    label: str
    field_key: str = ""
    field_type: str = "text"
    options: List[str] = []
    categories: List[str] = []


class CustomFieldReorderBody(BaseModel):
    scope: str
    ordered_ids: List[int]


class LayoutSaveBody(BaseModel):
    items: List[Dict[str, Any]]


class BatchDeleteBody(BaseModel):
    ids: List[int]


class DropFieldBody(BaseModel):
    scope: str
    key: str


class AdminUserCreateBody(BaseModel):
    username: str
    password: str
    display_name: str = ""
    role: str = "operator"


class AdminUserUpdateBody(BaseModel):
    display_name: str = ""
    role: str = "operator"


class AdminResetPwdBody(BaseModel):
    new_password: str


class ModuleCreateBody(BaseModel):
    name: str
    module_key: str = ""
    description: str = ""
    color: str = "#2563eb"


class ModuleUpdateBody(BaseModel):
    name: str
    description: str = ""
    color: str = "#2563eb"
    visible: bool = True


class ModuleReorderBody(BaseModel):
    ordered_keys: List[str]


class DynRecordBody(BaseModel):
    asset_tag: str = ""
    serial_number: str = ""
    custom_fields: Dict[str, Any] = {}


class LdapConfigBody(BaseModel):
    enabled: Optional[bool] = None
    server_url: Optional[str] = None
    domain: Optional[str] = None
    base_dn: Optional[str] = None
    bind_dn: Optional[str] = None
    bind_password: Optional[str] = None
    user_filter: Optional[str] = None
    operator_group_dn: Optional[str] = None
    default_role: Optional[str] = None
    verify_cert: Optional[bool] = None


class BrandConfigBody(BaseModel):
    site_name: Optional[str] = None
    site_subtitle: Optional[str] = None
    brand_color: Optional[str] = None
    footer_text: Optional[str] = None


class MaintenanceBody(BaseModel):
    asset_tag: str
    issue_desc: str
    vendor: str = ""
    cost: float = 0.0
    status: str = "维修中"
    notes: str = ""


class MaintenanceUpdateBody(BaseModel):
    status: str
    cost: Optional[float] = None
    vendor: Optional[str] = None
    notes: Optional[str] = None


class LoanBody(BaseModel):
    asset_tag: str
    borrower: str
    department: str = ""
    expected_return_date: Optional[str] = None
    note: str = ""
