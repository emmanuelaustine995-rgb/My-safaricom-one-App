#include "amount_guard.hpp"

namespace wallet {
bool is_valid_amount(std::int64_t amount_minor, std::int64_t maximum_minor) {
    return amount_minor > 0 && maximum_minor > 0 && amount_minor <= maximum_minor;
}
}
