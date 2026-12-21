grammar Domus;

// ===================== PARSER RULES =====================
program     : sentence EOF ;

sentence    : declareStmt
            | mutateStmt
            | ruleStmt
            | queryStmt
            | showStmt
            ;

declareStmt : DEFINE qualifier idList IN room=entityName AS expr ;
qualifier   : SENSOR | ACTUATOR ;
idList      : entityName COMMA idList
            | entityName
            ;

mutateStmt  : actionVerb room=entityName device=entityName (TO | AS) expr ;
actionVerb  : SET | SIMULATE ;

// Refinement of the reference grammar: a rule's action is always `set`
// (rules react to sensors by driving actuators; `simulate` is the outside world).
ruleStmt    : WHEN cond=expr THEN SET room=entityName device=entityName (TO | AS) value=expr ;

queryStmt   : WHAT IS STATUS OF room=entityName QUESTIONMARK?            # queryRoomStatus
            | WHAT IS room=entityName device=entityName (IN unitTarget)? QUESTIONMARK? # queryDeviceValue
            ;
unitTarget  : CELSIUS | FAHRENHEIT | SECONDS | MINUTES ;

showStmt    : SHOW (DEVICES | RULES | SYMBOL TABLE) ;

expr        : left=term compOp right=term                              # compExpr
            | term                                                     # singleTerm
            ;

term        : left=term arithOp right=atom                             # arithExpr
            | atom                                                     # singleAtom
            ;

atom        : TEMP_LIT                                                 # tempAtom
            | TIME_LIT                                                 # timeAtom
            | stateLit                                                 # boolAtom
            | room=entityName device=entityName                        # deviceRefAtom
            ;

stateLit    : ON | OFF | TRUE | FALSE ;

// ---- Names - Forms (v2) ------------------------------------------------------
// A name is a plain ID, a QUOTED_ID ("living room"), or a CONTEXTUAL word.
//  * RESERVED words (define set simulate when then in as to what is of show
//    on off true false) are NOT names unless quoted ("on").
//  * CONTEXTUAL words are keywords only where a rule names them explicitly, so
//    `define sensor status in kitchen as 20C` and `what is kitchen status` work.
// Ambiguity check (why this is safe): every contextual word is only ever accepted
// where the parser already expects a name, and every statement is delimited by
// RESERVED tokens (IN, AS, TO, THEN, OF, SET, ...). The one shared prefix is
// `WHAT IS STATUS OF name` vs `WHAT IS name name`: the first needs OF, which is
// reserved and so can never be a name, hence ALL(*) lookahead always decides.
entityName  : ID | QUOTED_ID | contextualWord ;
contextualWord : SENSOR | ACTUATOR | STATUS | DEVICES | RULES | SYMBOL | TABLE
               | CELSIUS | FAHRENHEIT | SECONDS | MINUTES ;
compOp      : GT | LT | GTE | LTE | EQ | NEQ ;
arithOp     : PLUS | MINUS ;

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

// "living room": starts with a letter/underscore so the canonical name is a valid ID.
QUOTED_ID   : '"' [a-zA-Z_] [a-zA-Z0-9_ \-]* '"' ;
ID          : [a-zA-Z_][a-zA-Z0-9_]* ;
WS          : [ \t\r\n]+ -> skip ;
