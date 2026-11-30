grammar Domus;

// ===================== PARSER RULES =====================
program : sentence EOF ;

sentence : declareStmt | mutateStmt | ruleStmt | queryStmt | showStmt | deleteStmt ;

declareStmt : DEFINE qualifier idList IN room=ID AS expr ;
qualifier : SENSOR | ACTUATOR ;
idList : ID COMMA idList | ID ;

mutateStmt : actionVerb room=ID device=ID (TO | AS) expr ;
actionVerb : SET | SIMULATE ;

// Refinement of the reference grammar: a rule's action is always `set`
// (rules react to sensors by driving actuators; `simulate` is the outside world).
ruleStmt: WHEN cond=expr THEN SET room=ID device=ID (TO | AS) value=expr ;

queryStmt: WHAT IS STATUS OF room=ID QUESTIONMARK?                  # queryRoomStatus
         | WHAT IS room=ID device=ID (IN unitTarget)? QUESTIONMARK? # queryDeviceValue
         ;
unitTarget: CELSIUS | FAHRENHEIT | SECONDS | MINUTES ;

showStmt: SHOW (DEVICES | RULES | SYMBOL TABLE) ;

// `delete rule 2` removes the 2nd rule, as numbered by `show rules`.
deleteStmt: DELETE RULE INT ;

expr: left=term compOp right=term                              # compExpr
    | term                                                     # singleTerm
    ;

term: left=term arithOp right=atom                             # arithExpr
    | atom                                                     # singleAtom
    ;

atom: TEMP_LIT                                                 # tempAtom
    | TIME_LIT                                                 # timeAtom
    | stateLit                                                 # boolAtom
    | room=ID device=ID                                        # deviceRefAtom
    ;

stateLit: ON | OFF | TRUE | FALSE ;
compOp: GT | LT | GTE | LTE | EQ | NEQ ;
arithOp: PLUS | MINUS ;

// ===================== LEXER RULES (keywords before ID) =====================
DEFINE      : 'define' ;
SENSOR      : 'sensor' ;
ACTUATOR    : 'actuator' ;
IN          : 'in' ;
AS          : 'as' ;
SET         : 'set' ;
SIMULATE    : 'simulate' ;
TO          : 'to' ;
WHEN        : 'when' ;
THEN        : 'then' ;
WHAT        : 'what' ;
IS          : 'is' ;
STATUS      : 'status' ;
OF          : 'of' ;
SHOW        : 'show' ;
DEVICES     : 'devices' ;
RULES       : 'rules' ;
DELETE      : 'delete' ;
RULE        : 'rule' ;
SYMBOL      : 'symbol' ;
TABLE       : 'table' ;
CELSIUS     : 'celsius' ;
FAHRENHEIT  : 'fahrenheit' ;
SECONDS     : 'seconds' ;
MINUTES     : 'minutes' ;
ON          : 'on' ;
OFF         : 'off' ;
TRUE        : 'true' ;
FALSE       : 'false' ;

TEMP_LIT    : '-'? [0-9]+ ('.' [0-9]+)? [CFcf] ;
TIME_LIT    : [0-9]+ ('.' [0-9]+)? [smSM] ;

INT         : [0-9]+ ;
GT          : '>' ;
LT          : '<' ;
GTE         : '>=' ;
LTE         : '<=' ;
EQ          : '==' ;
NEQ         : '!=' ;
PLUS        : '+' ;
MINUS       : '-' ;
COMMA       : ',' ;
QUESTIONMARK: '?' ;

ID          : [a-zA-Z_][a-zA-Z0-9_]* ;
WS          : [ \t\r\n]+ -> skip ;
