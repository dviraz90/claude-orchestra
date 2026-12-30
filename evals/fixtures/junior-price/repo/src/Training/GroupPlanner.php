<?php

declare(strict_types=1);

namespace Club\Training;

use Club\Course\Course;
use Club\Member\AgeGroup;
use Club\Member\Member;

/** Which group a member trains with. */
final class GroupPlanner
{
    public function groupFor(Member $member, Course $course): string
    {
        return $course->name . match (AgeGroup::on($course->startsOn, $member)) {
            AgeGroup::Child => ' for children',
            AgeGroup::Youth => ' for youth',
            AgeGroup::Adult => ' for adults',
        };
    }
}
