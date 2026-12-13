-- CS673SDB Project 1: Use HR database DUE: OCT 13
-- 1. Identifying compensation outliers against job benchmarks
-- methodologies covered: three CETs, window function AVG() OVER(), complex multiple joins
-- description: structure the code cleanly using separate, modular CTEs -- one for tracking aggregate metrics; 
-- one for de-normalizing geographic entities; one for a multi-faceted join combining global metrics with granular local details,
-- using a window function over a pre-aggregated subset

-- CTEs with employee information, average salary by jobs, average salary by departments, average salary by region
-- derivation from region average salary

WITH EMPLOYEE_INFO AS (
    SELECT
        E.EMPLOYEE_ID,
        E.FIRST_NAME
        || ' '
        || E.LAST_NAME                                   AS EMPLOYEE_NAME,
        E.DEPARTMENT_ID,
        D.DEPARTMENT_NAME,
        E.SALARY,
        D.LOCATION_ID,
        L.CITY,
        J.JOB_TITLE,
        E.JOB_ID,
        C.REGION_ID,
        C.COUNTRY_ID,
        E.SALARY * ( 1 + COALESCE(E.COMMISSION_PCT, 0) ) AS TOTAL_COMPENSATION
    FROM
             HR.EMPLOYEES E
        JOIN HR.DEPARTMENTS D ON E.DEPARTMENT_ID = D.DEPARTMENT_ID
        JOIN HR.LOCATIONS   L ON D.LOCATION_ID = L.LOCATION_ID
        JOIN HR.JOBS        J ON E.JOB_ID = J.JOB_ID
        JOIN HR.COUNTRIES   C ON C.COUNTRY_ID = L.COUNTRY_ID
        JOIN HR.REGIONS     R ON C.REGION_ID = R.REGION_ID
), JOB_SALARY_AVG AS (
    SELECT
        EMPLOYEE_INFO.*,
        AVG(TOTAL_COMPENSATION)
        OVER(PARTITION BY JOB_ID) AS AVERAGE_JOB_SALARY
    FROM
        EMPLOYEE_INFO
), DEPT_AVG AS (
    SELECT
        JOB_SALARY_AVG.*,
        AVG(TOTAL_COMPENSATION)
        OVER(PARTITION BY DEPARTMENT_ID) AS OVERALL_DEPT_AVG_SALARY
    FROM
        JOB_SALARY_AVG
), REGIONAL_JOB_AVG AS (
    SELECT
        DEPT_AVG.*,
        AVG(SALARY)
        OVER(PARTITION BY REGION_ID) AS OVERALL_REGIONAL_AVG_SALARY
    FROM
        DEPT_AVG
), SALARY_DEVIATION AS (
    SELECT
        REGIONAL_JOB_AVG.*,
        TOTAL_COMPENSATION - AVERAGE_JOB_SALARY -- overall_regional_avg_salary
         AS DEVIATION_FROM_REGIONAL_AVG
    FROM
        REGIONAL_JOB_AVG
)
SELECT
    EMPLOYEE_ID,
    EMPLOYEE_NAME,
    DEPARTMENT_NAME,
    CITY,
    JOB_TITLE,
    ROUND(SALARY, 2)                      AS SALARY,
    ROUND(AVERAGE_JOB_SALARY, 2)          AS AVERAGE_JOB_SALARY,
    ROUND(OVERALL_DEPT_AVG_SALARY, 2)     AS OVERALL_DEPT_AVG_SALARY,
    ROUND(DEVIATION_FROM_REGIONAL_AVG, 2) AS DEVIATION_FROM_REGIONAL_AVG
FROM
    SALARY_DEVIATION
WHERE
    DEVIATION_FROM_REGIONAL_AVG > 0
ORDER BY
    DEVIATION_FROM_REGIONAL_AVG DESC;

-- #2 Career Path Analysis & Promotion Trajectories
-- methodologies covered: CTEs,lead/lag window functions, complex multiway joins, set operators
-- description: Map and analyze relational employee states over time. 
-- merge historical transaction records(Job_history) with current operational records(employees) using a set operator inside a CTE
-- join this data with structural lookup metadata and implement sequence offsets(lead or lag) to track organizational progression paths
WITH CAREER_RECORDS AS (
    -- Historical employee roles
    SELECT
        JH.EMPLOYEE_ID,
        JH.JOB_ID,
        JH.DEPARTMENT_ID,
        JH.START_DATE,
        JH.END_DATE
    FROM
        HR.JOB_HISTORY JH
    UNION ALL

    -- Current employee roles
    SELECT
        E.EMPLOYEE_ID,
        E.JOB_ID,
        E.DEPARTMENT_ID,
        E.HIRE_DATE AS START_DATE,
        NULL        AS END_DATE
    FROM
        HR.EMPLOYEES E
), CAREER_DETAILS AS (
    SELECT
        CR.EMPLOYEE_ID,
        E.FIRST_NAME
        || ' '
        || E.LAST_NAME AS EMPLOYEE_NAME,
        CR.START_DATE,
        CR.END_DATE,
        J.JOB_TITLE,
        J.MAX_SALARY,
        D.DEPARTMENT_NAME
    FROM
             CAREER_RECORDS CR
        JOIN HR.EMPLOYEES   E ON CR.EMPLOYEE_ID = E.EMPLOYEE_ID
        JOIN HR.JOBS        J ON CR.JOB_ID = J.JOB_ID
        LEFT JOIN HR.DEPARTMENTS D ON CR.DEPARTMENT_ID = D.DEPARTMENT_ID
), PROMOTION_PATH AS (
    SELECT
        CAREER_DETAILS.*,
        LEAD(JOB_TITLE)
        OVER(PARTITION BY EMPLOYEE_ID
             ORDER BY
                 START_DATE
        ) AS NEXT_PROMOTED_TITLE,
        LAG(MAX_SALARY)
        OVER(PARTITION BY EMPLOYEE_ID
             ORDER BY
                 START_DATE
        ) AS PREVIOUS_ROLE_MAX_SALARY
    FROM
        CAREER_DETAILS
)
SELECT
    EMPLOYEE_ID,
    EMPLOYEE_NAME,
    TO_CHAR(START_DATE, 'YYYY-MM-DD') AS START_DATE,
    TO_CHAR(END_DATE, 'YYYY-MM-DD')   AS END_DATE,
    JOB_TITLE,
    DEPARTMENT_NAME,
    NEXT_PROMOTED_TITLE,
    PREVIOUS_ROLE_MAX_SALARY
FROM
    PROMOTION_PATH
WHERE
    NEXT_PROMOTED_TITLE IS NOT NULL
ORDER BY
    EMPLOYEE_ID,
    PROMOTION_PATH.START_DATE;  

-- #3. Departmental commission spans & peer group comparisons
-- methodologies covered: inline conditional logic(CASE statements), window functions(First_value,Last_value),complex multiway joins
-- description: focus on analyzing departmental commission structures and comparing individual performace against peer groups
SELECT
    E.FIRST_NAME
    || ' '
    || E.LAST_NAME                AS EMPLOYEE_NAME,
    D.DEPARTMENT_NAME,
    L.CITY,
    E.SALARY,
    COALESCE(E.COMMISSION_PCT, 0) AS COMMISSION_PCT,
    FIRST_VALUE(CONCAT(E.FIRST_NAME, ' ', E.LAST_NAME))
    OVER(PARTITION BY E.DEPARTMENT_ID
         ORDER BY
             E.SALARY DESC
    )                             AS HIGHEST_PAID_IN_DEPT,
    LAST_VALUE(E.FIRST_NAME
               || ' ' || E.LAST_NAME)
    OVER(PARTITION BY E.DEPARTMENT_ID
         ORDER BY
             E.SALARY DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
    )                             AS LOWEST_PAID_IN_DEPT
FROM
         HR.EMPLOYEES E
    JOIN HR.DEPARTMENTS D ON E.DEPARTMENT_ID = D.DEPARTMENT_ID
    JOIN HR.LOCATIONS   L ON D.LOCATION_ID = L.LOCATION_ID
ORDER BY
    D.DEPARTMENT_NAME,
    E.SALARY DESC;

-- #4. Organizaional hierarchy mapping
-- methodologies covered: recursive CTEs, complex mulltiway joins, string aggregation window functions
-- description: implement recursive graphy traversal to map the company structure. construct anchor and recursive members to walk
-- the corporate hierarchy chart, dynamically build organizational path strings, and execute analytical window aggregates across 
-- the generated graph structure
WITH ORG_HIERARCHY (
    EMPLOYEE_ID,
    MANAGER_ID,
    JOB_ID,
    DEPARTMENT_ID,
    EMPLOYEE_NAME,
    MANAGEMENT_LEVEL,
    REPORTING_LINE
) AS (

    -- Anchor member: top manager
    SELECT
        E.EMPLOYEE_ID,
        E.MANAGER_ID,
        E.JOB_ID,
        E.DEPARTMENT_ID,
        E.FIRST_NAME
        || ' '
        || E.LAST_NAME                    AS EMPLOYEE_NAME,
        1                                 AS MANAGEMENT_LEVEL,
        CAST(E.FIRST_NAME
             || ' '
             || E.LAST_NAME AS VARCHAR2(1000)) AS REPORTING_LINE
    FROM
        HR.EMPLOYEES E
    WHERE
        E.MANAGER_ID IS NULL
    UNION ALL

    -- Recursive member
    SELECT
        E.EMPLOYEE_ID,
        E.MANAGER_ID,
        E.JOB_ID,
        E.DEPARTMENT_ID,
        E.FIRST_NAME
        || ' '
        || E.LAST_NAME,
        H.MANAGEMENT_LEVEL + 1,
        H.REPORTING_LINE
        || ' -> '
        || E.FIRST_NAME
        || ' '
        || E.LAST_NAME
    FROM
             HR.EMPLOYEES E
        JOIN ORG_HIERARCHY H ON E.MANAGER_ID = H.EMPLOYEE_ID
), 
HIERARCHY_DETAILS AS (
    SELECT
        H.MANAGEMENT_LEVEL,
        H.EMPLOYEE_ID,
        H.EMPLOYEE_NAME,
        J.JOB_TITLE,
        D.DEPARTMENT_NAME,
        H.REPORTING_LINE
    FROM
             ORG_HIERARCHY H
        JOIN HR.JOBS        J ON H.JOB_ID = J.JOB_ID
        LEFT JOIN HR.DEPARTMENTS D ON H.DEPARTMENT_ID = D.DEPARTMENT_ID
)
SELECT
    MANAGEMENT_LEVEL,
    EMPLOYEE_NAME,
    JOB_TITLE,
    DEPARTMENT_NAME,
    REPORTING_LINE,
    COUNT(*)
    OVER(PARTITION BY MANAGEMENT_LEVEL) AS TOTAL_PEER_AT_LEVEL
FROM
    HIERARCHY_DETAILS
ORDER BY
    MANAGEMENT_LEVEL,
    EMPLOYEE_NAME;

-- #5. Managerial performance & team retentioin metrics
-- methodologies covered; multiple left/inner complex joins, aggregation over window, conditional analysics within CTEs
-- description: evaluate entity-relationship duality by joining the HR.EMPLOYEES table to itself and to HR.DEPARTMENTS under differenct keys
-- (analyzing an employee's performance specifically in their role as a manager). Pre_aggregate data in partitioned su-blocks before 
-- combining them into a comprehensive operational scorecard
WITH TEAM_METRICS AS (
    SELECT
        M.EMPLOYEE_ID        AS MANAGER_ID,
        COUNT(E.EMPLOYEE_ID) AS DIRECT_REPORTS_COUNT,
        AVG(E.SALARY)        AS AVG_TEAM_SALARY,
        SUM(E.SALARY)        AS TEAM_TOTAL_PAYROLL
    FROM
        HR.EMPLOYEES M
        LEFT JOIN HR.EMPLOYEES E ON E.MANAGER_ID = M.EMPLOYEE_ID
    GROUP BY
        M.EMPLOYEE_ID
), 
DEPARTMENT_ATTRITION AS (
    SELECT
        JH.DEPARTMENT_ID,
        COUNT(DISTINCT JH.EMPLOYEE_ID) AS DEPARTMENT_HISTORICAL_ATTRITION
    FROM
        HR.JOB_HISTORY JH
    GROUP BY
        JH.DEPARTMENT_ID
), 
MANAGER_METRICS AS (
    SELECT
        M.EMPLOYEE_ID                                   AS MANAGER_ID,
        M.FIRST_NAME
        || ' '
        || M.LAST_NAME                                  AS MANAGER_NAME,
        J.JOB_TITLE                                     AS MANAGER_TITLE,
        D.DEPARTMENT_NAME,
        TM.DIRECT_REPORTS_COUNT,
        TM.TEAM_TOTAL_PAYROLL,
        COALESCE(DA.DEPARTMENT_HISTORICAL_ATTRITION, 0) AS DEPARTMENT_HISTORICAL_ATTRITION,
        DENSE_RANK()
        OVER(PARTITION BY M.DEPARTMENT_ID
             ORDER BY
                 M.SALARY DESC
        )                                               AS MANAGER_PAYROLL_SCALE_RANK,
        CASE
            WHEN M.SALARY > TM.AVG_TEAM_SALARY THEN
                'Above Team Average'
            WHEN M.SALARY < TM.AVG_TEAM_SALARY THEN
                'Below Team Average'
            ELSE
                'At Team Average'
        END                                             AS COMPENSATION_VS_TEAM
    FROM
             HR.EMPLOYEES M
        INNER JOIN TEAM_METRICS         TM ON M.EMPLOYEE_ID = TM.MANAGER_ID
        INNER JOIN HR.JOBS              J ON M.JOB_ID = J.JOB_ID
        LEFT JOIN HR.DEPARTMENTS       D ON M.DEPARTMENT_ID = D.DEPARTMENT_ID
        LEFT JOIN DEPARTMENT_ATTRITION DA ON M.DEPARTMENT_ID = DA.DEPARTMENT_ID
    WHERE
        TM.DIRECT_REPORTS_COUNT > 0
)
SELECT
    MANAGER_ID,
    MANAGER_NAME,
    MANAGER_TITLE,
    DEPARTMENT_NAME,
    DIRECT_REPORTS_COUNT,
    TEAM_TOTAL_PAYROLL,
    DEPARTMENT_HISTORICAL_ATTRITION,
    MANAGER_PAYROLL_SCALE_RANK,
    COMPENSATION_VS_TEAM
FROM
    MANAGER_METRICS
ORDER BY
    TEAM_TOTAL_PAYROLL DESC,
    MANAGER_ID;