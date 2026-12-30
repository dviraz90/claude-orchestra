<?php

declare(strict_types=1);

namespace Warehouse;

use AddressLabel\Parcel;

final class LabelSize
{
    /** In millimetres: 8 for each line and 10 for the edges. */
    public function height(Parcel $parcel): int
    {
        return 10 + 8 * count(explode("\n", $parcel->label));
    }
}
