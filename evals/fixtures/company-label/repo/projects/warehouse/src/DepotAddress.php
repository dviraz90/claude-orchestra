<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Address;

final class DepotAddress
{
    /** Where parcels come back to. */
    public function address(): Address
    {
        return new Address('Parcel depot', 'Dock Street 1', '4020', 'Portside');
    }
}
