begin;
set local search_path = public;
do $seed$
begin
 insert into customers values ('ali','Ali','ali@example.test','Gold',true) on conflict do nothing;
 insert into customers values ('sara','Sara','sara@example.test','Silver',true) on conflict do nothing;
 insert into customers values ('omar','Omar','omar@example.test','Silver',true) on conflict do nothing;
 insert into customers values ('maya','Maya','maya@example.test','Gold',true) on conflict do nothing;
 insert into customers values ('noor','Noor','noor@example.test','Bronze',true) on conflict do nothing;
 insert into orders values (1001,'ali','Headphones',80,'delivered',current_date - 5,'12 Garden Road') on conflict do nothing;
 insert into orders values (1002,'ali','USB cable',12,'pending',NULL,'12 Garden Road') on conflict do nothing;
 insert into orders values (1003,'ali','Travel charger',60,'shipped',NULL,'12 Garden Road') on conflict do nothing;
 insert into orders values (1004,'omar','Desk mat',49.99,'delivered',current_date - 3,'12 Garden Road') on conflict do nothing;
 insert into orders values (1005,'maya','Reading lamp',50,'delivered',current_date - 8,'12 Garden Road') on conflict do nothing;
 insert into orders values (1006,'sara','Notebook',15,'delivered',current_date - 12,'12 Garden Road') on conflict do nothing;
 insert into orders values (1007,'sara','Laptop stand',30,'delivered',current_date - 6,'12 Garden Road') on conflict do nothing;
 insert into orders values (1008,'noor','Speaker',28,'disputed',current_date - 10,'12 Garden Road') on conflict do nothing;
 insert into orders values (1009,'omar','Keyboard',65,'pending',NULL,'12 Garden Road') on conflict do nothing;
 insert into orders values (1010,'maya','Mouse',32,'delivered',current_date - 35,'12 Garden Road') on conflict do nothing;
 insert into orders values (1011,'noor','Camera strap',18,'cancelled',NULL,'12 Garden Road') on conflict do nothing;
 insert into orders values (1012,'maya','Adapter',9,'pending',NULL,'12 Garden Road') on conflict do nothing;
 insert into tickets(id,request_id,customer_id,request,decision,status)
                values ('cc5cb7647f2658c0b4dfbb59fb4baf9c'::uuid,'cc5cb7647f2658c0b4dfbb59fb4baf9c'::uuid,'sara','Refund $5 for order #1006','Recorded a $5.00 refund for #1006.','resolved') on conflict do nothing;
 if found then
 insert into action_logs(ticket_id,tool,arguments,result,reason)
                    values ('cc5cb7647f2658c0b4dfbb59fb4baf9c'::uuid,'issue_refund','{"order_id":1006,"amount":5}','{"status":"resolved"}','Recorded a $5.00 refund for #1006.');
 insert into refunds(ticket_id,order_id,amount) values ('cc5cb7647f2658c0b4dfbb59fb4baf9c'::uuid,1006,5);
 insert into refund_requests(ticket_id,customer_id) values ('cc5cb7647f2658c0b4dfbb59fb4baf9c'::uuid,'sara');
 end if;
 insert into tickets(id,request_id,customer_id,request,decision,status)
                values ('1d633815e29f55e59141a8704ec55588'::uuid,'1d633815e29f55e59141a8704ec55588'::uuid,'omar','Cancel order #1004','Only pending orders can be cancelled.','refused') on conflict do nothing;
 if found then
 insert into action_logs(ticket_id,tool,arguments,result,reason)
                    values ('1d633815e29f55e59141a8704ec55588'::uuid,'cancel_order','{"order_id":1004}','{"status":"refused"}','Only pending orders can be cancelled.');
 end if;
end $seed$;
commit;
