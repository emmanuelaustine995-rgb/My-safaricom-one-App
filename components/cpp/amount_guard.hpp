#pragma once
#include <cstdint>

namespace wallet {
// Amounts are represented as whole minor currency units (for KES, cents).
bool is_valid_amount(std::int64_t amount_minor, std::int64_t maximum_minor);
}
