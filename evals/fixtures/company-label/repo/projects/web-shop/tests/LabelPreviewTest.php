<?php

declare(strict_types=1);

namespace WebShop\Tests;

use AddressLabel\Address;
use PHPUnit\Framework\TestCase;
use WebShop\LabelPreview;

final class LabelPreviewTest extends TestCase
{
    public function testBreaksTheLines(): void
    {
        self::assertSame('<p>Kim Berg<br>Harbour Road 8<br>4021 Portside</p>', (new LabelPreview())->html(new Address('Kim Berg', 'Harbour Road 8', '4021', 'Portside')));
    }
}
