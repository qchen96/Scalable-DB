-- #1. Identifying compensation outliers against job benchmarks
-- methodologies covered: three CETs, window function AVG() OVER(), complex multiple joins
-- description: structure the code cleanly using separate, modular CTEs -- one for tracking aggregate metrics; 
-- one for de-normalizing geographic entities; one for a multi-faceted join combining global metrics with granular local details,
-- using a window function over a pre-aggregated subset

WITH aggregate_metrics AS (
    SELECT
        e.job_id,
        AVG(
            e.salary * (1 + COALESCE(e.commission_pct,0))
        ) AS average_job_salary

    FROM HR.EMPLOYEES e

    GROUP BY e.job_id
),

geographic_entities AS (
    SELECT
        d.department_id,
        d.department_name,
        l.city

    FROM HR.DEPARTMENTS d

    JOIN HR.LOCATIONS l
        ON d.location_id = l.location_id
),

employee_analysis AS (
    SELECT
        e.employee_id,
        CONCAT(e.first_name, ' ', e.last_name)
            AS employee_name,

        e.salary,

        e.salary * (1 + COALESCE(e.commission_pct, 0))
            AS total_compensation,

        j.job_title,
        g.department_name,
        g.city,

        a.average_job_salary,

        AVG(e.salary) OVER (
            PARTITION BY e.department_id
        ) AS overall_dept_avg_salary

    FROM HR.EMPLOYEES e

    JOIN aggregate_metrics a
        ON e.job_id = a.job_id

    JOIN geographic_entities g
        ON e.department_id = g.department_id

    JOIN HR.JOBS j
        ON e.job_id = j.job_id
)

SELECT
    employee_id,
    employee_name,
    department_name,
    city,
    job_title,

    ROUND(salary, 2)
        AS salary,

    ROUND(average_job_salary, 2)
        AS average_job_salary,

    ROUND(overall_dept_avg_salary, 2)
        AS overall_dept_avg_salary,

    ROUND(
        total_compensation - average_job_salary,
        2
    ) AS deviation_from_global_job_avg

FROM employee_analysis

ORDER BY deviation_from_global_job_avg DESC;

-- #2 Career Path Analysis & Promotion Trajectories
-- methodologies covered: CTEs,lead/lag window functions, complex multiway joins, set operators
-- description: Map and analyze relational employee states over time. 
-- merge historical transaction records(Job_history) with current operational records(employees) using a set operator inside a CTE
-- join this data with structural lookup metadata and implement sequence offsets(lead or lag) to track organizational progression paths


WITH career_records AS (

    -- Historical employee roles
    SELECT
        jh.employee_id,
        jh.job_id,
        jh.department_id,
        jh.start_date,
        jh.end_date

    FROM HR.JOB_HISTORY jh

    UNION ALL

    -- Current employee roles
    SELECT
        e.employee_id,
        e.job_id,
        e.department_id,
        e.hire_date AS start_date,
        NULL AS end_date

    FROM HR.EMPLOYEES e
),

career_details AS (
    SELECT
        cr.employee_id,
        CONCAT(e.first_name, ' ', e.last_name)
            AS employee_name,

        cr.start_date,
        cr.end_date,

        j.job_title,
        j.max_salary,

        d.department_name

    FROM career_records cr

    JOIN HR.EMPLOYEES e
        ON cr.employee_id = e.employee_id

    JOIN HR.JOBS j
        ON cr.job_id = j.job_id

    LEFT JOIN HR.DEPARTMENTS d
        ON cr.department_id = d.department_id
),

promotion_path AS (
    SELECT
        career_details.*,

        LEAD(job_title) OVER (
            PARTITION BY employee_id
            ORDER BY start_date
        ) AS next_promoted_title,

        LAG(max_salary) OVER (
            PARTITION BY employee_id
            ORDER BY start_date
        ) AS previous_role_max_salary

    FROM career_details
)

SELECT
    employee_id,
    employee_name,
    start_date,
    end_date, 
    job_title,
    department_name,
    next_promoted_title,
    previous_role_max_salary

FROM promotion_path

WHERE NOT (
    next_promoted_title IS NULL
)

ORDER BY
    employee_id,
    start_date;

-- #3. Departmental commission spans & peer group comparisons
-- methodologies covered: inline conditional logic(CASE statements), window functions(First_value,Last_value),complex multiway joins
-- description: focus on analyzing departmental commission structures and comparing individual performace against peer groups

SELECT
    CONCAT(e.first_name, ' ', e.last_name) AS employee_name,
    d.department_name,
    l.city,
    e.salary,
    e.commission_pct,

    FIRST_VALUE(
        CONCAT(e.first_name, ' ', e.last_name)
    ) OVER (
        PARTITION BY e.department_id
        ORDER BY e.salary DESC
    ) AS highest_paid_in_dept,

    LAST_VALUE(
        CONCAT(e.first_name, ' ', e.last_name)
    ) OVER (
        PARTITION BY e.department_id
        ORDER BY e.salary DESC
        ROWS BETWEEN UNBOUNDED PRECEDING
                 AND UNBOUNDED FOLLOWING
    ) AS lowest_paid_in_dept

FROM HR.EMPLOYEES e

JOIN HR.DEPARTMENTS d
    ON e.department_id = d.department_id

JOIN HR.LOCATIONS l
    ON d.location_id = l.location_id

ORDER BY
    d.department_name,
    e.salary DESC;

-- #4. Organizaional hierarchy mapping
-- methodologies covered: recursive CTEs, complex mulltiway joins, string aggregation window functions
-- description: implement recursive graphy traversal to map the company structure. construct anchor and recursive members to walk
-- the corporate hierarchy chart, dynamically build organizational path strings, and execute analytical window aggregates across 
-- the generated graph structure

WITH org_hierarchy (
    employee_id,
    manager_id,
    job_id,
    department_id,
    employee_name,
    management_level,
    reporting_line
) AS (

    -- Anchor member: top manager
    SELECT
        e.employee_id,
        e.manager_id,
        e.job_id,
        e.department_id,
        e.first_name || ' ' || e.last_name AS employee_name,
        1 AS management_level,
        CAST(
            e.first_name || ' ' || e.last_name
            AS VARCHAR2(1000)
        ) AS reporting_line

    FROM HR.EMPLOYEES e
    WHERE e.manager_id IS NULL

    UNION ALL

    -- Recursive member
    SELECT
        e.employee_id,
        e.manager_id,
        e.job_id,
        e.department_id,
        e.first_name || ' ' || e.last_name,
        h.management_level + 1,

        h.reporting_line
            || ' -> '
            || e.first_name
            || ' '
            || e.last_name

    FROM HR.EMPLOYEES e

    JOIN org_hierarchy h
        ON e.manager_id = h.employee_id
),

hierarchy_details AS (
    SELECT
        h.management_level,
        h.employee_id,
        h.employee_name,
        j.job_title,
        d.department_name,
        h.reporting_line

    FROM org_hierarchy h

    JOIN HR.JOBS j
        ON h.job_id = j.job_id

    LEFT JOIN HR.DEPARTMENTS d
        ON h.department_id = d.department_id
)

SELECT
    management_level,
    employee_name,
    job_title,
    department_name,
    reporting_line,

    COUNT(*) OVER (
        PARTITION BY management_level
    ) AS total_peer_at_level

FROM hierarchy_details

ORDER BY
    management_level,
    employee_name;

-- #5. Managerial performance & team retentioin metrics
-- methodologies covered; multiple left/inner complex joins, aggregation over window, conditional analysics within CTEs
-- description: evaluate entity-relationship duality by joining the HR.EMPLOYEES table to itself and to HR.DEPARTMENTS under differenct keys
-- (analyzing an employee's performance specifically in their role as a manager). Pre_aggregate data in partitioned su-blocks before 
-- combining them into a comprehensive operational scorecard

WITH team_metrics AS (
    SELECT
        m.employee_id AS manager_id,

        COUNT(e.employee_id)
            AS direct_reports_count,

        AVG(e.salary)
            AS avg_team_salary,

        SUM(e.salary)
            AS team_total_payroll

    FROM HR.EMPLOYEES m

    LEFT JOIN HR.EMPLOYEES e
        ON e.manager_id = m.employee_id

    GROUP BY m.employee_id
),

department_attrition AS (
    SELECT
        jh.department_id,

        COUNT(DISTINCT jh.employee_id)
            AS department_historical_attrition

    FROM HR.JOB_HISTORY jh

    GROUP BY jh.department_id
),

manager_metrics AS (
    SELECT
        m.employee_id
            AS manager_id,

        m.first_name || ' ' || m.last_name
            AS manager_name,

        j.job_title
            AS manager_title,

        d.department_name,

        tm.direct_reports_count,

        tm.team_total_payroll,

        COALESCE(
            da.department_historical_attrition,
            0
        ) AS department_historical_attrition,

        DENSE_RANK() OVER (
            PARTITION BY m.department_id
            ORDER BY m.salary DESC
        ) AS manager_payroll_scale_rank,

        CASE
            WHEN m.salary > tm.avg_team_salary
                THEN 'Above Team Average'

            WHEN m.salary < tm.avg_team_salary
                THEN 'Below Team Average'

            ELSE 'At Team Average'
        END AS compensation_vs_team

    FROM HR.EMPLOYEES m

    INNER JOIN team_metrics tm
        ON m.employee_id = tm.manager_id

    INNER JOIN HR.JOBS j
        ON m.job_id = j.job_id

    LEFT JOIN HR.DEPARTMENTS d
        ON m.department_id = d.department_id

    LEFT JOIN department_attrition da
        ON m.department_id = da.department_id

    WHERE tm.direct_reports_count > 0
)

SELECT
    manager_id,
    manager_name,
    manager_title,
    department_name,
    direct_reports_count,
    team_total_payroll,
    department_historical_attrition,
    manager_payroll_scale_rank,
    compensation_vs_team

FROM manager_metrics

ORDER BY
    direct_reports_count DESC,
    manager_id;