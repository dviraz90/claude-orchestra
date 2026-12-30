<?php

declare(strict_types=1);

namespace AddressLabel;

/** A parcel on its way from the shop to the customer. */
final class Parcel
{
    /** @param string $label the text of the label, as it is on the parcel */
    public function __construct(
        public readonly int $order,
        public readonly string $label,
    ) {
    }
}
